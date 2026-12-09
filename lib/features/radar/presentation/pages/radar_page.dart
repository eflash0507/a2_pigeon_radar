import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../l10n/generated/app_localizations.dart';
import '../../../../shared/ui/organisms/player_list.dart';
import '../../../../shared/ui/organisms/responsive_content_frame.dart';
import '../../domain/models/radar_state.dart';
import '../controllers/radar_controller.dart';

class RadarPage extends ConsumerStatefulWidget {
  const RadarPage({super.key});

  @override
  ConsumerState<RadarPage> createState() => _RadarPageState();
}

class _RadarPageState extends ConsumerState<RadarPage> {
  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      if (mounted) {
        unawaited(ref.read(radarControllerProvider.notifier).initialize());
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(radarControllerProvider);
    final groups = ref.watch(radarGroupedListProvider);
    final controller = ref.read(radarControllerProvider.notifier);
    final l10n = AppLocalizations.of(context);
    final colors = Theme.of(context).colorScheme;
    return ResponsiveContentFrame(
      child: CustomScrollView(
        key: const PageStorageKey('radar-roster-scroll'),
        slivers: [
          SliverToBoxAdapter(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Semantics(
                  liveRegion: true,
                  child: Text(
                    l10n.displayedPlayers(groups.displayedCount),
                    key: const ValueKey('player-count'),
                    style: Theme.of(context).textTheme.titleLarge,
                  ),
                ),
                const SizedBox(height: 8),
                Semantics(
                  liveRegion: true,
                  child: Text(
                    _statusLabel(state, l10n),
                    key: const ValueKey('capture-status'),
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color:
                          state.status == RadarStatus.error
                              ? colors.error
                              : colors.onSurfaceVariant,
                    ),
                  ),
                ),
                const Divider(height: 24),
              ],
            ),
          ),
          PlayerList(
            groups: groups,
            elySoundEnabled: state.elySoundEnabled,
            asmoSoundEnabled: state.asmoSoundEnabled,
            canChangeSound: state.canChangeSound,
            onFactionSoundChanged:
                (factionCode, enabled) =>
                    unawaited(controller.setFactionSound(factionCode, enabled)),
          ),
          SliverFillRemaining(
            hasScrollBody: false,
            child: Padding(
              padding: const EdgeInsets.only(top: 18, bottom: 8),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.end,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    l10n.observationNotice,
                    key: const ValueKey('observation-notice'),
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      color: colors.onSurfaceVariant,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      FilledButton.icon(
                        key: const ValueKey('capture-toggle'),
                        onPressed:
                            state.captureRequested
                                ? state.busy
                                    ? null
                                    : controller.stop
                                : state.canStart
                                ? controller.start
                                : null,
                        icon: Icon(
                          state.captureRequested
                              ? Icons.stop
                              : Icons.play_arrow,
                        ),
                        label: Text(
                          state.captureRequested ? l10n.stop : l10n.start,
                        ),
                      ),
                      if (state.status == RadarStatus.error ||
                          (!state.captureRequested && state.adapters.isEmpty))
                        OutlinedButton.icon(
                          key: const ValueKey('retry'),
                          onPressed: state.busy ? null : controller.retry,
                          icon: const Icon(Icons.refresh),
                          label: Text(l10n.retry),
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }

  String _statusLabel(RadarState state, AppLocalizations l10n) {
    if (state.status == RadarStatus.error) {
      return switch (state.errorCode) {
        'npcap_unavailable' => l10n.errorNpcap,
        'capture_permission' => l10n.errorPermission,
        'device_unavailable' => l10n.errorDevice,
        'python_unavailable' => l10n.errorPython,
        'backend_missing' => l10n.errorBackend,
        'vendor_integrity_error' => l10n.errorDecoder,
        'protocol_error' || 'invalid_command' => l10n.errorProtocol,
        'stream_error' => l10n.errorStream,
        'capacity_exceeded' => l10n.errorCapacity,
        'service_timeout' => l10n.errorTimeout,
        _ => l10n.errorCapture,
      };
    }
    if (state.busy && !state.captureRequested) return l10n.statusInitializing;
    return switch (state.status) {
      RadarStatus.idle => l10n.statusIdle,
      RadarStatus.waiting => l10n.statusWaiting,
      RadarStatus.syncing => l10n.statusSyncing,
      RadarStatus.capturing => l10n.statusCapturing,
      RadarStatus.stopped => l10n.statusStopped,
      RadarStatus.error => l10n.errorCapture,
    };
  }
}
