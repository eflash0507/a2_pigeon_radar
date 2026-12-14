import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../../app/position_test_launcher.dart';
import '../../../../app/window_opacity.dart';
import '../../../../app/window_layout.dart';
import '../../../../l10n/generated/app_localizations.dart';
import '../../../../shared/ui/organisms/player_list.dart';
import '../../../../shared/ui/organisms/pvp_history_dialog.dart';
import '../../../../shared/ui/organisms/responsive_content_frame.dart';
import '../../domain/models/radar_state.dart';
import '../controllers/radar_controller.dart';

class RadarPage extends ConsumerStatefulWidget {
  const RadarPage({super.key, this.manageWindow = false});
  final bool manageWindow;

  @override
  ConsumerState<RadarPage> createState() => _RadarPageState();
}

class _RadarPageState extends ConsumerState<RadarPage> {
  RadarViewMode _viewMode = RadarViewMode.farm;
  bool _changingView = false;
  bool _openingPositionTest = false;
  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      if (mounted) {
        unawaited(ref.read(radarControllerProvider.notifier).initialize());
      }
    });
  }

  Future<void> _setViewMode(RadarViewMode mode) async {
    if (_changingView || mode == _viewMode) return;
    setState(() => _changingView = true);
    try {
      if (widget.manageWindow && Platform.isWindows) {
        await applyRadarViewMode(mode, previous: _viewMode);
      }
      if (mounted) setState(() => _viewMode = mode);
    } on Exception {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(AppLocalizations.of(context).viewModeError)),
        );
      }
    } finally {
      if (mounted) setState(() => _changingView = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(radarControllerProvider);
    final farmGroups = ref.watch(radarGroupedListProvider);
    final groups =
        _viewMode == RadarViewMode.raid
            ? RadarGroupedList.fromContacts(
              state.players,
              ownFactionCode: ref.watch(declaredOwnFactionProvider),
              visibleLimit: 16,
            )
            : farmGroups;
    final controller = ref.read(radarControllerProvider.notifier);
    final l10n = AppLocalizations.of(context);
    final compact = _viewMode != RadarViewMode.farm;
    return ResponsiveContentFrame(
      fullWidth: compact,
      child: CustomScrollView(
        key:
            _viewMode == RadarViewMode.farm
                ? const PageStorageKey('radar-roster-scroll')
                : PageStorageKey('radar-roster-scroll-${_viewMode.name}'),
        slivers: [
          SliverToBoxAdapter(
            child:
                compact
                    ? _compactHeader(context, state, groups, controller)
                    : _farmHeader(context, state, groups),
          ),
          PlayerList(
            groups: groups,
            raid: _viewMode == RadarViewMode.raid,
            watch: _viewMode == RadarViewMode.watch,
            elySoundEnabled: state.elySoundEnabled,
            asmoSoundEnabled: state.asmoSoundEnabled,
            canChangeSound: state.canChangeSound,
            onFactionSoundChanged:
                (factionCode, enabled) =>
                    unawaited(controller.setFactionSound(factionCode, enabled)),
          ),
          if (!compact)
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
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: 10),
                    _actions(context, state, controller, compact: false),
                  ],
                ),
              ),
            ),
        ],
      ),
    );
  }

  Future<void> _openPositionTest() async {
    if (_openingPositionTest) return;
    final launcher = ref.read(positionTestLauncherProvider);
    if (launcher == null) return;
    setState(() => _openingPositionTest = true);
    try {
      await launcher.open();
    } on Exception {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(AppLocalizations.of(context).positionTestError),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _openingPositionTest = false);
    }
  }

  Widget _modeControls(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      _modeMenu(context),
      if (ref.watch(positionTestLauncherProvider) != null)
        _smallButton(
          key: const ValueKey('position-test-open'),
          label: AppLocalizations.of(context).positionTest,
          icon: Icons.my_location_outlined,
          onPressed:
              _openingPositionTest
                  ? null
                  : () => unawaited(_openPositionTest()),
        ),
      _smallButton(
        key: const ValueKey('pvp-history-open'),
        label: AppLocalizations.of(context).pvpHistory,
        icon: Icons.history,
        onPressed:
            () => showDialog<void>(
              context: context,
              builder: (_) => const PvpHistoryDialog(),
            ),
      ),
    ],
  );

  Widget _modeMenu(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    String label(RadarViewMode mode) => switch (mode) {
      RadarViewMode.farm => l10n.viewFarm,
      RadarViewMode.raid => l10n.viewRaid,
      RadarViewMode.watch => l10n.viewWatch,
    };
    return SizedBox(
      width: 104,
      height: 28,
      child: PopupMenuButton<RadarViewMode>(
        key: const ValueKey('view-mode-menu'),
        tooltip: l10n.viewMode,
        initialValue: _viewMode,
        enabled: !_changingView,
        padding: EdgeInsets.zero,
        onSelected: (mode) => unawaited(_setViewMode(mode)),
        itemBuilder:
            (context) => [
              for (final mode in RadarViewMode.values)
                CheckedPopupMenuItem(
                  key: ValueKey('view-mode-${mode.name}'),
                  value: mode,
                  checked: mode == _viewMode,
                  child: Text(label(mode)),
                ),
            ],
        child: Row(
          mainAxisAlignment: MainAxisAlignment.end,
          children: [
            const Icon(Icons.view_quilt_outlined, size: 16),
            const SizedBox(width: 4),
            Flexible(
              child: Text(
                label(_viewMode),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ),
            const Icon(Icons.arrow_drop_down, size: 16),
          ],
        ),
      ),
    );
  }

  Widget _status(
    BuildContext context,
    RadarState state, {
    bool compact = false,
  }) {
    final l10n = AppLocalizations.of(context);
    final text = _statusLabel(state, l10n);
    return Tooltip(
      message: text,
      excludeFromSemantics: true,
      child: Semantics(
        liveRegion: true,
        child: Text(
          text,
          key: const ValueKey('capture-status'),
          maxLines: compact ? 1 : null,
          overflow: compact ? TextOverflow.ellipsis : null,
          style: Theme.of(context).textTheme.bodySmall?.copyWith(
            color:
                state.status == RadarStatus.error
                    ? Theme.of(context).colorScheme.error
                    : Theme.of(context).colorScheme.onSurfaceVariant,
          ),
        ),
      ),
    );
  }

  Widget _farmHeader(
    BuildContext context,
    RadarState state,
    RadarGroupedList groups,
  ) {
    final l10n = AppLocalizations.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Semantics(
                liveRegion: true,
                child: Text(
                  l10n.displayedPlayers(groups.displayedCount),
                  key: const ValueKey('player-count'),
                  style: Theme.of(context).textTheme.titleLarge,
                ),
              ),
            ),
            const SizedBox(width: 8),
            const _OpacitySlider(),
          ],
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            Expanded(child: _status(context, state)),
            const SizedBox(width: 8),
            _modeControls(context),
          ],
        ),
        const Divider(height: 24),
      ],
    );
  }

  Widget _compactHeader(
    BuildContext context,
    RadarState state,
    RadarGroupedList groups,
    RadarController controller,
  ) {
    final l10n = AppLocalizations.of(context);
    final count =
        _viewMode == RadarViewMode.watch
            ? l10n.trackedPlayers(groups.ownTotal + groups.opposingTotal)
            : l10n.displayedPlayersCompact(groups.displayedCount);
    return LayoutBuilder(
      builder: (context, constraints) {
        final summary = Tooltip(
          message: '$count · ${_statusLabel(state, l10n)}',
          child: Row(
            children: [
              Flexible(
                child: Text(
                  count,
                  key: const ValueKey('player-count'),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
              const SizedBox(width: 6),
              Flexible(child: _status(context, state, compact: true)),
            ],
          ),
        );
        final controls = <Widget>[
          _modeControls(context),
          const _OpacitySlider(),
          _actions(context, state, controller, compact: true),
          if (_viewMode == RadarViewMode.watch)
            _smallButton(
              key: const ValueKey('view-expand'),
              label: l10n.viewExpand,
              icon: Icons.unfold_more,
              onPressed:
                  _changingView
                      ? null
                      : () => unawaited(_setViewMode(RadarViewMode.farm)),
            ),
          Tooltip(
            message: l10n.compactObservationNotice,
            child: Semantics(
              label: l10n.viewInformation,
              child: const SizedBox(
                width: 22,
                height: 28,
                child: Icon(Icons.info_outline, size: 16),
              ),
            ),
          ),
        ];
        return Column(
          children: [
            if (constraints.maxWidth <
                300 +
                    120 *
                        (MediaQuery.textScalerOf(context).scale(12) / 12)) ...[
              summary,
              Wrap(alignment: WrapAlignment.end, children: controls),
            ] else
              Row(children: [Expanded(child: summary), ...controls]),
            const Divider(height: 8),
          ],
        );
      },
    );
  }

  Widget _smallButton({
    required Key key,
    required String label,
    required IconData icon,
    required VoidCallback? onPressed,
  }) => SizedBox.square(
    dimension: 28,
    child: IconButton(
      key: key,
      tooltip: label,
      onPressed: onPressed,
      icon: Icon(icon, size: 18),
      padding: EdgeInsets.zero,
      constraints: const BoxConstraints.tightFor(width: 28, height: 28),
      style: IconButton.styleFrom(
        minimumSize: const Size.square(28),
        tapTargetSize: MaterialTapTargetSize.shrinkWrap,
      ),
    ),
  );

  Widget _actions(
    BuildContext context,
    RadarState state,
    RadarController controller, {
    required bool compact,
  }) {
    final l10n = AppLocalizations.of(context);
    final label = state.captureRequested ? l10n.stop : l10n.start;
    final icon = state.captureRequested ? Icons.stop : Icons.play_arrow;
    final VoidCallback? onPressed =
        state.captureRequested
            ? state.busy
                ? null
                : controller.stop
            : (state.canStart ||
                (!state.busy &&
                    (state.status == RadarStatus.error ||
                        state.adapters.isEmpty)))
            ? controller.start
            : null;
    return Wrap(
      spacing: compact ? 0 : 8,
      runSpacing: 8,
      children: [
        if (compact)
          _smallButton(
            key: const ValueKey('capture-toggle'),
            label: label,
            icon: icon,
            onPressed: onPressed,
          )
        else
          FilledButton.icon(
            key: const ValueKey('capture-toggle'),
            onPressed: onPressed,
            icon: Icon(icon),
            label: Text(label),
          ),
      ],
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
        'ipc_protocol_error' || 'invalid_command' => l10n.errorProtocol,
        'stream_error' => l10n.errorStream,
        'capacity_exceeded' => l10n.errorCapacity,
        'service_timeout' => l10n.errorTimeout,
        _ => l10n.errorCapture,
      };
    }
    if (state.errorCode == 'auto_no_match') return l10n.networkAutoNoMatch;
    if (state.errorCode == 'auto_ambiguous') return l10n.networkAutoAmbiguous;
    if (state.errorCode == 'aion_protocol_incompatible') {
      return l10n.errorAionFormat;
    }
    if (state.errorCode == 'auto_detecting') return l10n.networkAutoDetecting;
    if (state.busy && !state.captureRequested) return l10n.statusInitializing;
    return switch (state.status) {
      RadarStatus.idle => l10n.statusIdle,
      RadarStatus.waiting => l10n.statusWaiting,
      RadarStatus.syncing ||
      RadarStatus.reconnecting => l10n.statusReconnecting,
      RadarStatus.capturing => l10n.statusCapturing,
      RadarStatus.stopped => l10n.statusStopped,
      RadarStatus.error => l10n.errorCapture,
    };
  }
}

// Single-use presentation atom; native setting/state lives outside the page.
class _OpacitySlider extends StatelessWidget {
  const _OpacitySlider();

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: radarWindowOpacity,
    builder: (context, _) {
      final l10n = AppLocalizations.of(context);
      final percent = (radarWindowOpacity.value * 100).round();
      final label = l10n.windowOpacityValue(percent);
      final hint = radarWindowOpacity.failed ? l10n.windowOpacityError : label;
      return Tooltip(
        message: hint,
        excludeFromSemantics: true,
        child: Semantics(
          label: l10n.windowOpacity,
          hint: radarWindowOpacity.failed ? l10n.windowOpacityError : null,
          child: SizedBox(
            width: 104,
            height: 28,
            child: SliderTheme(
              data: SliderTheme.of(context).copyWith(
                trackHeight: 2,
                thumbShape: const RoundSliderThumbShape(enabledThumbRadius: 5),
                overlayShape: const RoundSliderOverlayShape(overlayRadius: 10),
                showValueIndicator: ShowValueIndicator.onlyForDiscrete,
              ),
              child: Slider(
                key: const ValueKey('window-opacity'),
                value: radarWindowOpacity.value,
                min: WindowOpacity.minimum,
                max: WindowOpacity.maximum,
                divisions: WindowOpacity.divisions,
                label: '$percent %',
                semanticFormatterCallback:
                    (value) => l10n.windowOpacityValue((value * 100).round()),
                activeColor:
                    radarWindowOpacity.failed
                        ? Theme.of(context).colorScheme.error
                        : null,
                onChanged:
                    (value) => unawaited(radarWindowOpacity.setOpacity(value)),
              ),
            ),
          ),
        ),
      );
    },
  );
}
