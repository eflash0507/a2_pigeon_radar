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
  static const maxPvpHistory = 50;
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
  Future<void>? _closing;
  Timer? _retryTimer;
  Timer? _stableTimer;
  int _attempts = 0;
  int _epoch = 0;
  bool _acceptMessages = false;
  static const _retryDelays = [1, 3, 10];
  static const _recoverable = {
    'service_exited',
    'service_io_error',
    'service_timeout',
    'capture_failed',
  };

  bool _current(int epoch) => !_disposed && epoch == _epoch;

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

  Future<void> _initialize({bool resume = false}) async {
    final epoch = ++_epoch;
    final closing = _closing;
    if (closing != null) await closing;
    if (!_current(epoch)) return;
    _acceptMessages = true;
    _emit(
      _state.copyWith(
        status: resume ? RadarStatus.reconnecting : RadarStatus.waiting,
        players: [],
        revision: -1,
        pvpHistory: _closedHistory(),
        busy: !resume,
        captureRequested: resume,
        clearError: true,
      ),
    );
    final ready = Completer<void>();
    _interfacesReady = ready;
    try {
      await _source.open();
      if (!_current(epoch)) return;
      _connected = true;
      await _applySoundSettings(
        _state.elySoundEnabled,
        _state.asmoSoundEnabled,
      );
      if (!_current(epoch) || !_connected) return;
      await _source.send({'command': 'interfaces'});
      await ready.future.timeout(const Duration(seconds: 5));
      if (resume && _current(epoch) && _connected && _state.captureRequested) {
        await _sendStart(epoch);
      }
    } on Object catch (error) {
      if (_current(epoch)) _fail(_errorCode(error));
    } finally {
      if (identical(_interfacesReady, ready)) _interfacesReady = null;
    }
  }

  void selectAdapter(String? id) {
    if (_disposed || _state.busy || _state.captureRequested) return;
    if (id != null && !_state.adapters.any((adapter) => adapter.id == id)) {
      return;
    }
    _emit(
      _state.copyWith(
        selectedAdapterId: id,
        clearSelection: id == null,
        players: [],
      ),
    );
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
    final epoch = _epoch;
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
      if (_current(epoch)) _fail(_errorCode(error));
    } finally {
      if (identical(_soundReady, ready)) {
        _soundReady = null;
        _requestedSoundSettings = null;
      }
    }
  }

  Future<void> start() async {
    if (_disposed ||
        _state.busy ||
        _state.captureRequested ||
        _stopReady != null) {
      return;
    }
    if (!_connected || _state.adapters.isEmpty) await retry();
    if (_disposed || !_connected || !_state.canStart) return;
    _attempts = 0; // A deliberate user start begins a new incident budget.
    await _sendStart(_epoch);
  }

  Future<void> _sendStart(int epoch) async {
    if (!_current(epoch) || !_connected) return;
    _emit(
      _state.copyWith(
        status: RadarStatus.waiting,
        players: [],
        busy: false,
        captureRequested: true,
        clearError: true,
      ),
    );
    try {
      await _source.send({
        'command': 'start',
        if (_state.selectedAdapterId == null)
          'auto': true
        else
          'device': _state.selectedAdapterId,
      });
    } on Object catch (error) {
      if (_current(epoch)) _fail(_errorCode(error));
    }
  }

  Future<void> stop() async {
    if (_disposed || !_state.captureRequested || _state.busy) return;
    _retryTimer?.cancel();
    _stableTimer?.cancel();
    if (!_connected || _state.status == RadarStatus.reconnecting) {
      ++_epoch;
      _acceptMessages = false;
      _connected = false;
      _settleWaits();
      _emit(
        _state.copyWith(
          status: RadarStatus.stopped,
          players: [],
          captureRequested: false,
          busy: true,
          soundSettingsPending: false,
          clearError: true,
        ),
      );
      _closing = _source.close();
      await _closing;
      final initializing = _initializing;
      if (initializing != null) await initializing;
      _emit(_state.copyWith(busy: false));
      return;
    }
    final epoch = _epoch;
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
      if (_current(epoch)) _fail(_errorCode(error));
    } finally {
      _stopReady = null;
    }
  }

  Future<void> retry() async {
    if (_disposed || _state.busy) return;
    _retryTimer?.cancel();
    _stableTimer?.cancel();
    ++_epoch;
    _acceptMessages = false;
    _connected = false;
    _settleWaits();
    _closing = _source.close();
    await _closing;
    final initializing = _initializing;
    if (initializing != null) await initializing;
    await initialize();
  }

  void _receive(Map<String, Object?> message) {
    if (_disposed || !_acceptMessages) return;
    try {
      if (message['schemaVersion'] is! int || message['schemaVersion'] != 1) {
        throw const FormatException('schema_version');
      }
      switch (message['type']) {
        case 'pvp_history':
          if (_state.captureRequested || _stopReady != null) {
            _receivePvpHistory(message['entries']);
          }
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
      // Optional history must never interrupt the live roster.
      if (message['type'] == 'pvp_history') return;
      _fail('ipc_protocol_error');
    }
  }

  List<PvpEncounter> _closedHistory() => [
    for (final entry in _state.pvpHistory) entry.finish(PvpOutcome.unfinished),
  ];

  void _receivePvpHistory(Object? raw) {
    if (raw is! List || raw.isEmpty || raw.length > maxPvpHistory) return;
    final received = <String, PvpEncounter>{};
    for (final item in raw) {
      final entry = PvpEncounter.fromJson(item);
      if (received.containsKey(entry.id)) return;
      received[entry.id] = entry;
    }
    // A replacement service starts with an empty history. Keep older sessions
    // and only accept the outcome of an already known encounter.
    final previous = _state.pvpHistory;
    final ids = previous.map((entry) => entry.id).toSet();
    final merged = [
      for (final entry in received.values)
        if (!ids.contains(entry.id)) entry,
      for (final entry in previous)
        entry.finish(received[entry.id]?.outcome ?? entry.outcome),
    ];
    _emit(_state.copyWith(pvpHistory: merged.take(maxPvpHistory).toList()));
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
            : null;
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
    final device = message['device'];
    if (device != null &&
        (device is! String || !_state.adapters.any((a) => a.id == device))) {
      throw const FormatException('selected_device');
    }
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
    if (status == RadarStatus.reconnecting) {
      throw const FormatException('status');
    }
    if (status == RadarStatus.capturing && _state.captureRequested) {
      _stableTimer ??= Timer(const Duration(seconds: 30), () {
        if (!_disposed &&
            _connected &&
            _state.status == RadarStatus.capturing) {
          _attempts = 0;
        }
        _stableTimer = null;
      });
    } else {
      _stableTimer?.cancel();
      _stableTimer = null;
    }
    // A new child advertises readiness before sound/interface acknowledgements.
    // It must not cancel the user's capture intent during automatic recovery.
    if (status == RadarStatus.idle &&
        _interfacesReady != null &&
        _state.captureRequested &&
        _stopReady == null) {
      return;
    }
    if (status == RadarStatus.error) {
      _fail(code as String? ?? 'capture_error');
      return;
    }
    if (_stopReady != null && status != RadarStatus.stopped) return;
    if (status == RadarStatus.stopped || status == RadarStatus.idle) {
      _emit(
        _state.copyWith(
          status: status,
          errorCode: code as String?,
          players: [],
          pvpHistory: _closedHistory(),
          captureRequested: false,
          busy: _interfacesReady != null,
          clearError: code == null,
        ),
      );
      _stableTimer?.cancel();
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
          errorCode: code as String?,
          clearError: code == null,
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

  void _settleWaits() {
    final ready = _interfacesReady;
    if (ready != null && !ready.isCompleted) ready.complete();
    final stopped = _stopReady;
    if (stopped != null && !stopped.isCompleted) stopped.complete();
    _finishSoundWait();
  }

  void _fail(String code) {
    if (_disposed || !_acceptMessages) return;
    final resume =
        _state.captureRequested &&
        _recoverable.contains(code) &&
        _attempts < _retryDelays.length;
    ++_epoch;
    _acceptMessages = false;
    _connected = false;
    _retryTimer?.cancel();
    _stableTimer?.cancel();
    _stableTimer = null;
    _settleWaits();
    _emit(
      _state.copyWith(
        status: resume ? RadarStatus.reconnecting : RadarStatus.error,
        pvpHistory: _closedHistory(),
        players: [],
        busy: false,
        captureRequested: resume,
        errorCode: code,
        soundSettingsPending: false,
      ),
    );
    _closing = _source.close();
    if (resume) {
      final epoch = _epoch;
      final delay = _retryDelays[_attempts++];
      _retryTimer = Timer(Duration(seconds: delay), () async {
        final initializing = _initializing;
        if (initializing != null) await initializing;
        if (!_current(epoch) || !_state.captureRequested) return;
        _initializing = _initialize(resume: true).whenComplete(() {
          _initializing = null;
        });
        await _initializing;
      });
    }
  }

  Future<void> shutdown() => _shutdown ??= _dispose();

  Future<void> _dispose() async {
    if (_disposed) return;
    _emit(
      _state.copyWith(
        status: RadarStatus.stopped,
        players: [],
        pvpHistory: const [],
        captureRequested: false,
        busy: false,
        soundSettingsPending: false,
      ),
    );
    _disposed = true;
    ++_epoch;
    _acceptMessages = false;
    _retryTimer?.cancel();
    _stableTimer?.cancel();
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
