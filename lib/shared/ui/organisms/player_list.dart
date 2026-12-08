import 'package:flutter/material.dart';

import '../../../features/radar/domain/models/radar_contact.dart';
import '../../../features/radar/domain/models/radar_state.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../atoms/faction_marker.dart';
import '../molecules/player_row.dart';

class PlayerList extends StatelessWidget {
  const PlayerList({super.key, required this.groups});
  final RadarGroupedList groups;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    String factionName(int code) =>
        code == 1 ? l10n.factionElyosPlural : l10n.factionAsmodiansPlural;
    return SliverMainAxisGroup(
      slivers: [
        _group(
          context,
          id: 'opposing',
          factionCode: groups.opposingFactionCode,
          title: l10n.opposingFaction(factionName(groups.opposingFactionCode)),
          players: groups.opposingPlayers,
        ),
        _group(
          context,
          id: 'own',
          factionCode: groups.ownFactionCode,
          title: l10n.ownFaction(factionName(groups.ownFactionCode)),
          players: groups.ownPlayers,
        ),
      ],
    );
  }

  Widget _group(
    BuildContext context, {
    required String id,
    required int factionCode,
    required String title,
    required List<RadarContact> players,
  }) {
    final l10n = AppLocalizations.of(context);
    final rowIndices = <Key, int>{
      for (var index = 0; index < players.length; index++)
        ValueKey(players[index].key): index * 2,
    };
    return SliverMainAxisGroup(
      key: ValueKey('faction-group-$id'),
      slivers: [
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                FactionMarker(
                  key: ValueKey('faction-title-$id'),
                  factionCode: factionCode,
                  label: title,
                ),
                const Spacer(),
                Text(
                  l10n.groupCount(
                    players.length,
                    RadarGroupedList.perFactionLimit,
                  ),
                  key: ValueKey('faction-count-$id'),
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ],
            ),
          ),
        ),
        if (players.isEmpty)
          SliverToBoxAdapter(
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 16),
              child: Text(
                l10n.emptyPlayers,
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
            ),
          )
        else
          SliverList(
            delegate: SliverChildBuilderDelegate(
              (context, index) {
                if (index.isOdd) {
                  return const SizedBox(height: 2);
                }
                final contact = players[index ~/ 2];
                return PlayerRow(key: ValueKey(contact.key), contact: contact);
              },
              childCount: players.length * 2 - 1,
              findChildIndexCallback: (key) => rowIndices[key],
            ),
          ),
      ],
    );
  }
}
