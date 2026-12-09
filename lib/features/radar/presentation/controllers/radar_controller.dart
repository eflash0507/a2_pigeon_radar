import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../data/radar_process_source.dart';
import '../../data/radar_repository.dart';
import '../../domain/models/radar_state.dart';

final radarRepositoryProvider = Provider<RadarRepository>((ref) {
  final repository = RadarRepository(LocalRadarProcessSource());
  ref.onDispose(() => unawaited(repository.shutdown()));
  return repository;
});

final radarControllerProvider = NotifierProvider<RadarController, RadarState>(
  RadarController.new,
);

// User-declared display context, independent of captured player identities.
final declaredOwnFactionProvider = Provider<int>((ref) => 2);

final radarGroupedListProvider = Provider<RadarGroupedList>((ref) {
  final contacts = ref.watch(
    radarControllerProvider.select((state) => state.players),
  );
  return RadarGroupedList.fromContacts(
    contacts,
    ownFactionCode: ref.watch(declaredOwnFactionProvider),
  );
});

class RadarController extends Notifier<RadarState> {
  late RadarRepository _repository;

  @override
  RadarState build() {
    _repository = ref.watch(radarRepositoryProvider);
    final subscription = _repository.changes.listen((value) => state = value);
    ref.onDispose(() => unawaited(subscription.cancel()));
    return _repository.current;
  }

  Future<void> initialize() => _repository.initialize();
  void selectAdapter(String? id) => _repository.selectAdapter(id);
  Future<void> setFactionSound(int factionCode, bool enabled) =>
      _repository.setFactionSound(factionCode, enabled);
  Future<void> start() => _repository.start();
  Future<void> stop() => _repository.stop();
  Future<void> retry() => _repository.retry();
  Future<void> shutdown() => _repository.shutdown();
}
