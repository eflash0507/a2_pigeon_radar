import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../../../features/radar/domain/models/radar_contact.dart';
import '../../../features/radar/domain/models/radar_state.dart';
import '../../../features/radar/presentation/controllers/radar_controller.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../molecules/player_row.dart';

class PvpHistoryDialog extends ConsumerWidget {
  const PvpHistoryDialog({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final history = ref.watch(
      radarControllerProvider.select((state) => state.pvpHistory),
    );
    final l10n = AppLocalizations.of(context);
    final time = DateFormat('HH:mm:ss');
    return Dialog(
      key: const ValueKey('pvp-history-dialog'),
      insetPadding: const EdgeInsets.all(4),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 390, maxHeight: 520),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(10, 2, 4, 2),
              child: Row(
                children: [
                  Expanded(
                    child: Text(
                      l10n.pvpHistory,
                      style: Theme.of(context).textTheme.titleMedium,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  IconButton(
                    key: const ValueKey('pvp-history-close'),
                    tooltip:
                        MaterialLocalizations.of(context).closeButtonTooltip,
                    onPressed: () => Navigator.pop(context),
                    icon: const Icon(Icons.close, size: 18),
                    constraints: const BoxConstraints.tightFor(
                      width: 28,
                      height: 28,
                    ),
                    padding: EdgeInsets.zero,
                  ),
                ],
              ),
            ),
            Flexible(
              child:
                  history.isEmpty
                      ? SingleChildScrollView(
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Text(
                            l10n.pvpEmpty,
                            key: const ValueKey('pvp-history-empty'),
                          ),
                        ),
                      )
                      : ListView.separated(
                        key: const ValueKey('pvp-history-list'),
                        padding: const EdgeInsets.fromLTRB(8, 0, 8, 6),
                        shrinkWrap: true,
                        itemCount: history.length,
                        separatorBuilder: (_, _) => const Divider(height: 12),
                        itemBuilder:
                            (context, index) =>
                                _entry(context, history[index], time),
                      ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _entry(BuildContext context, PvpEncounter entry, DateFormat time) {
    final l10n = AppLocalizations.of(context);
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final (label, color) = switch (entry.outcome) {
      PvpOutcome.ongoing => (l10n.pvpOngoing, colors.primary),
      PvpOutcome.ownZero => (l10n.pvpOwnZero, colors.error),
      PvpOutcome.opponentZero => (l10n.pvpOpponentZero, colors.tertiary),
      PvpOutcome.unfinished => (l10n.pvpUnfinished, colors.onSurfaceVariant),
    };
    final date = DateTime.fromMillisecondsSinceEpoch(
      (entry.startedAt * 1000).floor(),
    );
    return DefaultTextStyle(
      key: ValueKey('pvp-encounter-${entry.id}'),
      style: theme.textTheme.bodySmall!.copyWith(
        color: colors.onSurfaceVariant,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: 6,
            children: [
              Text(time.format(date)),
              Text(entry.incoming ? l10n.pvpIncoming : l10n.pvpOutgoing),
              DecoratedBox(
                decoration: BoxDecoration(
                  color: color.withValues(alpha: .12),
                  borderRadius: BorderRadius.circular(4),
                ),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 6,
                    vertical: 1,
                  ),
                  child: Text(
                    label,
                    key: ValueKey('pvp-outcome-${entry.id}'),
                    style: TextStyle(color: color, fontWeight: FontWeight.w600),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 3),
          PlayerRow(contact: entry.opponent, frozenAt: entry.startedAt),
          const SizedBox(height: 3),
          Wrap(
            spacing: 8,
            children: [
              Text(
                l10n.pvpVersus(entry.ownName),
                style: TextStyle(
                  color: colors.onSurface,
                  fontWeight: FontWeight.w600,
                ),
              ),
              if (entry.ownClass != RadarClass.unknown)
                Text(PlayerRow.classLabel(entry.ownClass, l10n)),
              if (entry.ownLevel case final level?)
                Text(l10n.appearanceLevel(level.toString())),
            ],
          ),
        ],
      ),
    );
  }
}
