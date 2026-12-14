import 'dart:async';

import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../../../features/radar/domain/models/radar_distance.dart';
import '../../../l10n/generated/app_localizations.dart';

// One low-frequency presentation clock, stopped when no badge is mounted.
class _DistanceClock extends ChangeNotifier {
  Timer? _timer;
  double get now => DateTime.now().microsecondsSinceEpoch / 1000000;

  @override
  void addListener(VoidCallback listener) {
    super.addListener(listener);
    _timer ??= Timer.periodic(
      const Duration(milliseconds: 500),
      (_) => notifyListeners(),
    );
  }

  @override
  void removeListener(VoidCallback listener) {
    super.removeListener(listener);
    if (!hasListeners) {
      _timer?.cancel();
      _timer = null;
    }
  }
}

final _clock = _DistanceClock();

// History keeps the same labels, tooltip and semantics without a live listener.
Widget _withClock(
  BuildContext context,
  double? frozenAt, {
  required TransitionBuilder builder,
  Widget? child,
}) =>
    frozenAt == null
        ? ListenableBuilder(listenable: _clock, builder: builder, child: child)
        : builder(context, child);

({String label, String description, bool old, bool? above}) _presentation(
  BuildContext context,
  RadarDistance distance,
  double? frozenAt,
) {
  final l10n = AppLocalizations.of(context);
  final view = distance.viewAt(frozenAt ?? _clock.now);
  final numbers = NumberFormat('0.#', l10n.localeName);
  final label =
      view.meters == null
          ? l10n.distanceUnknown
          : '${l10n.distanceEstimate(view.meters!.round().toString())}${view.old ? '*' : ''}';
  String age(double? value) => value == null ? '—' : numbers.format(value);
  final fr = l10n.localeName.startsWith('fr');
  final description = [
    label,
    if (view.above case final bool above)
      above
          ? (fr ? 'Plus haut' : 'Above you')
          : (fr ? 'Plus bas' : 'Below you'),
    view.expired
        ? l10n.distanceFeedExpired
        : view.meters == null
        ? l10n.distanceUnavailable
        : view.old
        ? l10n.distanceOld
        : l10n.distanceRecent,
    l10n.distanceAges(age(view.ownAge), age(view.contactAge)),
    l10n.distanceSources(
      distance.ownSource ?? '—',
      distance.contactSource ?? '—',
    ),
    l10n.distanceNotice,
  ].join('\n');
  return (
    label: label,
    description: description,
    old: view.old,
    above: view.above,
  );
}

/// Kept outside the row's ExcludeSemantics so its ageing remains accessible.
class PlayerDistanceSemantics extends StatelessWidget {
  const PlayerDistanceSemantics({
    super.key,
    required this.distance,
    required this.child,
    this.frozenAt,
  });
  final RadarDistance distance;
  final Widget child;
  final double? frozenAt;

  @override
  Widget build(BuildContext context) => _withClock(
    context,
    frozenAt,
    child: child,
    builder:
        (context, child) => MergeSemantics(
          child: Semantics(
            label: _presentation(context, distance, frozenAt).description,
            child: child,
          ),
        ),
  );
}

class PlayerDistance extends StatelessWidget {
  const PlayerDistance({super.key, required this.distance, this.frozenAt});
  final RadarDistance distance;
  final double? frozenAt;

  @override
  Widget build(BuildContext context) => _withClock(
    context,
    frozenAt,
    builder: (context, _) {
      final value = _presentation(context, distance, frozenAt);
      final above = value.above;
      final label = Text(
        value.label,
        key: const ValueKey('player-distance-value'),
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        textAlign: TextAlign.right,
        style: Theme.of(context).textTheme.bodySmall?.copyWith(
          fontSize: 11,
          height: 1.2,
          fontWeight: FontWeight.w700,
          color: value.old ? const Color(0xffffd27a) : Colors.white,
        ),
      );
      return Tooltip(
        key: const ValueKey('player-distance-tooltip'),
        message: value.description,
        excludeFromSemantics: true,
        child:
            above == null
                ? label
                : FittedBox(
                  fit: BoxFit.scaleDown,
                  alignment: Alignment.centerRight,
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      label,
                      Icon(
                        above
                            ? Icons.arrow_upward_rounded
                            : Icons.arrow_downward_rounded,
                        size: 11,
                        color:
                            above
                                ? const Color(0xff53f5a1)
                                : const Color(0xffff6262),
                      ),
                    ],
                  ),
                ),
      );
    },
  );
}
