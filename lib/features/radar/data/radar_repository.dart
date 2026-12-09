import 'dart:async';

import '../domain/models/radar_contact.dart';
import '../domain/models/radar_state.dart';
import 'radar_process_source.dart';

class RadarRepository {
  RadarRepository(this._source) {
    _subscription = _source.messages.listen(
      _receive,
      onError: (Object error) => _fail(_errorCode(error)),
    );
  }

  static const maxPlayers = 4096;
  static const maxAdapters = 256;
  final RadarSource _source;
  final _changes = StreamController<RadarState>.broadcast(sync: true);
  late final StreamSubscription<Map<String, Object?>> _subscription;
  RadarState _state = RadarState();
  bool _disposed = false;
  bool _connected = false;
  Future<void>? _initializing;
  Completer<void>? _interfacesReady;
  Completer<void>? _stopReady;
  Completer<void>? _soundReady;
  ({bool elyEnabled, bool asmoEnabled})? _requestedSoundSettings;
  Future<void>? _shutdown;

  RadarState get current => _state;
  Stream<RadarState> get changes => _changes.stream;

  void _emit(RadarState next) {
    if (_disposed) return;
    _state = next;
    _changes.add(next);
  }

  Future<void> initialize() {
    if (_disposed || _connected) return Future.value();
    return _initializing ??= _initialize().whenComplete(() {
      _initializing = null;
    });
  }

  Future<void> _initialize() async {
    _emit(
      _state.copyWith(
        status: RadarStatus.waiting,
        players: [],
        revision: -1,
        busy: true,
        captureRequested: false,
        clearError: true,
      ),
    );
    final ready = Completer<void>();
    _interfacesReady = ready;
    try {
      await _source.open();
      if (_disposed) return;
      _connected = true;
      await _applySoundSettings(
        _state.elySoundEnabled,
        _state.asmoSoundEnabled,
      );
      if (_disposed || !_connected) return;
      await _source.send({'command': 'interfaces'});
      await ready.future.timeout(const Duration(seconds: 5));
    } on Object catch (error) {
      _fail(_errorCode(error));
    } finally {
      _interfacesReady = null;
    }
  }

  void selectAdapter(String? id) {
    if (_disposed || _state.busy || _state.captureRequested) return;
    if (id == null || !_state.adapters.any((adapter) => adapter.id == id)) {
      return;
    }
    _emit(_state.copyWith(selectedAdapterId: id, players: []));
  }

  Future<void> setFactionSound(int factionCode, bool enabled) async {
    if (_disposed || !_connected || !_state.canChangeSound) return;
    if (factionCode != 1 && factionCode != 2) return;
    final elyEnabled = factionCode == 1 ? enabled : _state.elySoundEnabled;
    final asmoEnabled = factionCode == 2 ? enabled : _state.asmoSoundEnabled;
    if (elyEnabled == _state.elySoundEnabled &&
        asmoEnabled == _state.asmoSoundEnabled) {
      return;
    }
    await _applySoundSettings(elyEnabled, asmoEnabled);
  }

  Future<void> _applySoundSettings(bool elyEnabled, bool asmoEnabled) async {
    final ready = Completer<void>();
    _soundReady = ready;
    _requestedSoundSettings = (
      elyEnabled: elyEnabled,
      asmoEnabled: asmoEnabled,
    );
    _emit(_state.copyWith(soundSettingsPending: true));
    try {
      await _source.send({
        'command': 'sound_settings',
        'elyEnabled': elyEnabled,
        'asmoEnabled': asmoEnabled,
      });
      await ready.future.timeout(const Duration(seconds: 5));
    } on Object catch (error) {
      _fail(_errorCode(error));
    } finally {
      if (identical(_soundReady, ready)) {
        _soundReady = null;
        _requestedSoundSettings = null;
      }
    }
  }

  Future<void> start() async {
    if (_disposed || !_connected || _stopReady != null || !_state.canStart) {
      return;
    }
    _emit(
      _state.copyWith(
        status: RadarStatus.waiting,
        players: [],
        busy: true,
        captureRequested: true,
        clearError: true,
      ),
    );
    try {
      await _source.send({
        'command': 'start',
        'device': _state.selectedAdapterId,
      });
      _emit(_state.copyWith(busy: _stopReady != null));
    } on Object catch (error) {
      _fail(_errorCode(error));
    }
  }

  Future<void> stop() async {
    if (_disposed || !_state.captureRequested || _state.busy) return;
    // Hide the previous roster immediately; ignore snapshots already in flight.
    _emit(
      _state.copyWith(
        status: RadarStatus.stopped,
        players: [],
        captureRequested: false,
        busy: true,
      ),
    );
    final stopped = Completer<void>();
    _stopReady = stopped;
    try {
      await _source.send({'command': 'stop'});
      // The service sends its empty snapshot before this acknowledgement.
      // A flushed command alone must not permit a new capture to race it.
      await stopped.future.timeout(const Duration(seconds: 5));
      _emit(_state.copyWith(busy: false));
    } on Object catch (error) {
      _fail(_errorCode(error));
    } finally {
      _stopReady = null;
    }
  }

  Future<void> retry() async {
    if (_disposed || _state.busy) return;
    _connected = false;
    await _source.close();
    await initialize();
  }

  void _receive(Map<String, Object?> message) {
    if (_disposed || _state.status == RadarStatus.error) return;
    try {
      if (message['schemaVersion'] is! int || message['schemaVersion'] != 1) {
        throw const FormatException('schema_version');
      }
      switch (message['type']) {
        case 'interfaces':
          _receiveAdapters(message['adapters']);
        case 'snapshot':
          _receiveSnapshot(message);
        case 'status':
          _receiveStatus(message);
        case 'sound_settings':
          _receiveSoundSettings(message);
        default:
          throw const FormatException('message_type');
      }
    } on FormatException {
      _fail('protocol_error');
    }
  }

  void _receiveSoundSettings(Map<String, Object?> message) {
    final elyEnabled = message['elyEnabled'];
    final asmoEnabled = message['asmoEnabled'];
    final ready = _soundReady;
    final requested = _requestedSoundSettings;
    if (elyEnabled is! bool ||
        asmoEnabled is! bool ||
        ready == null ||
        ready.isCompleted ||
        requested == null ||
        elyEnabled != requested.elyEnabled ||
        asmoEnabled != requested.asmoEnabled) {
      throw const FormatException('sound_settings');
    }
    _emit(
      _state.copyWith(
        elySoundEnabled: elyEnabled,
        asmoSoundEnabled: asmoEnabled,
        soundSettingsPending: false,
      ),
    );
    ready.complete();
  }

  void _finishSoundWait() {
    final ready = _soundReady;
    _soundReady = null;
    _requestedSoundSettings = null;
    if (ready != null && !ready.isCompleted) ready.complete();
  }

  void _receiveAdapters(Object? raw) {
    if (raw is! List || raw.length > maxAdapters) {
      throw const FormatException('adapters');
    }
    final adapters = <NetworkAdapter>[];
    final ids = <String>{};
    for (final item in raw) {
      if (item is! Map || item['id'] is! String || item['name'] is! String) {
        throw const FormatException('adapter');
      }
      final id = item['id'] as String;
      final name = item['name'] as String;
      if (id.isEmpty ||
          id.length > 1024 ||
          name.isEmpty ||
          name.length > 1024 ||
          !ids.add(id)) {
        throw const FormatException('adapter');
      }
      adapters.add(NetworkAdapter(id: id, name: name));
    }
    final selected =
        ids.contains(_state.selectedAdapterId)
            ? _state.selectedAdapterId
            : adapters.firstOrNull?.id;
    _emit(
      _state.copyWith(
        adapters: adapters,
        selectedAdapterId: selected,
        clearSelection: selected == null,
        // start() may also ask the service to refresh its interface list.
        // Such metadata is not an acknowledgement of an in-flight stop.
        busy: _stopReady != null || (_state.captureRequested && _state.busy),
        status:
            _stopReady != null
                ? RadarStatus.stopped
                : _state.captureRequested
                ? _state.status
                : RadarStatus.idle,
      ),
    );
    final ready = _interfacesReady;
    if (ready != null && !ready.isCompleted) ready.complete();
  }

  void _receiveSnapshot(Map<String, Object?> message) {
    final revision = message['revision'];
    final raw = message['players'];
    if (revision is! int ||
        revision < 0 ||
        raw is! List ||
        raw.length > maxPlayers) {
      throw const FormatException('snapshot');
    }
    if (revision <= _state.revision) return;
    final players = <RadarContact>[];
    final keys = <String>{};
    for (final item in raw) {
      if (item is! Map<String, dynamic>) throw const FormatException('contact');
      final contact = RadarContact.fromJson(Map<String, Object?>.from(item));
      if (!keys.add(contact.key)) throw const FormatException('duplicate_key');
      players.add(contact);
    }
    _emit(
      _state.copyWith(
        revision: revision,
        players: _state.captureRequested ? players : [],
      ),
    );
  }

  void _receiveStatus(Map<String, Object?> message) {
    final rawStatus = message['status'];
    final code = message['code'];
    if (rawStatus is! String || (code != null && code is! String)) {
      throw const FormatException('status');
    }
    final matches = RadarStatus.values.where(
      (value) => value.name == rawStatus,
    );
    if (matches.isEmpty) throw const FormatException('status');
    final status = matches.first;
    if (status == RadarStatus.error) {
      _fail(code as String? ?? 'capture_error');
      return;
    }
    if (_stopReady != null && status != RadarStatus.stopped) return;
    if (status == RadarStatus.stopped || status == RadarStatus.idle) {
      _emit(
        _state.copyWith(
          status: status,
          players: [],
          captureRequested: false,
          busy: _interfacesReady != null,
          clearError: true,
        ),
      );
      final stopped = _stopReady;
      if (status == RadarStatus.stopped &&
          stopped != null &&
          !stopped.isCompleted) {
        stopped.complete();
      }
    } else if (_state.captureRequested) {
      _emit(
        _state.copyWith(
          status: status,
          busy: false,
          clearError: true,
          players: status == RadarStatus.syncing ? [] : _state.players,
        ),
      );
    }
  }

  String _errorCode(Object error) =>
      error is RadarSourceException
          ? error.code
          : error is TimeoutException
          ? 'service_timeout'
          : 'service_io_error';

  void _fail(String code) {
    if (_disposed) return;
    _connected = false;
    _emit(
      _state.copyWith(
        status: RadarStatus.error,
        players: [],
        busy: false,
        captureRequested: false,
        errorCode: code,
        soundSettingsPending: false,
      ),
    );
    final ready = _interfacesReady;
    if (ready != null && !ready.isCompleted) ready.complete();
    final stopped = _stopReady;
    if (stopped != null && !stopped.isCompleted) stopped.complete();
    _finishSoundWait();
    unawaited(_source.close());
  }

  Future<void> shutdown() => _shutdown ??= _dispose();

  Future<void> _dispose() async {
    if (_disposed) return;
    _emit(
      _state.copyWith(
        status: RadarStatus.stopped,
        players: [],
        captureRequested: false,
        busy: false,
        soundSettingsPending: false,
      ),
    );
    _disposed = true;
    _finishSoundWait();
    final ready = _interfacesReady;
    if (ready != null && !ready.isCompleted) ready.complete();
    final stopped = _stopReady;
    if (stopped != null && !stopped.isCompleted) stopped.complete();
    await _subscription.cancel();
    await _source.dispose();
    await _changes.close();
  }
}
