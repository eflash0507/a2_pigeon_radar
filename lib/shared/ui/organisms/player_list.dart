import 'package:flutter/material.dart';

import '../../../app/window_layout.dart';
import '../../../features/radar/domain/models/radar_contact.dart';
import '../../../features/radar/domain/models/radar_state.dart';
import '../../../l10n/generated/app_localizations.dart';
import '../atoms/faction_marker.dart';
import '../molecules/player_row.dart';

class PlayerList extends StatelessWidget {
  const PlayerList({
    super.key,
    required this.groups,
    required this.elySoundEnabled,
    required this.asmoSoundEnabled,
    required this.canChangeSound,
    required this.onFactionSoundChanged,
    this.raid = false,
    this.watch = false,
  });
  final RadarGroupedList groups;
  final bool elySoundEnabled;
  final bool asmoSoundEnabled;
  final bool canChangeSound;
  final void Function(int factionCode, bool enabled) onFactionSoundChanged;
  final bool raid;
  final bool watch;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    String factionName(int code) =>
        code == 1 ? l10n.factionElyosPlural : l10n.factionAsmodiansPlural;
    if (raid || watch) return _sideBySide(context);
    return SliverMainAxisGroup(
      slivers: [
        _group(
          context,
          id: 'opposing',
          factionCode: groups.opposingFactionCode,
          title: l10n.opposingFaction(factionName(groups.opposingFactionCode)),
          players: groups.opposingPlayers,
          total: groups.opposingTotal,
        ),
        _group(
          context,
          id: 'own',
          factionCode: groups.ownFactionCode,
          title: l10n.ownFaction(factionName(groups.ownFactionCode)),
          players: groups.ownPlayers,
          total: groups.ownTotal,
        ),
      ],
    );
  }

  Widget _sideBySide(BuildContext context) => SliverToBoxAdapter(
    child: LayoutBuilder(
      builder: (context, constraints) {
        final gap = watch ? 12.0 : 16.0;
        final textScale = MediaQuery.textScalerOf(context).scale(14) / 14;
        final minimumGroup = watch ? 136 * textScale : radarMinimumCardWidth;
        final sideBySide = constraints.maxWidth >= minimumGroup * 2 + gap;
        final groupWidth =
            sideBySide
                ? (constraints.maxWidth - gap) / 2
                : constraints.maxWidth;
        final ely = _compactGroup(context, factionCode: 1, width: groupWidth);
        final asmo = _compactGroup(context, factionCode: 2, width: groupWidth);
        return sideBySide
            ? Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [ely, SizedBox(width: gap), asmo],
            )
            : Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [ely, SizedBox(height: gap), asmo],
            );
      },
    ),
  );

  Widget _compactGroup(
    BuildContext context, {
    required int factionCode,
    required double width,
  }) {
    final columns = ((width + 6) / (radarReferenceCardWidth + 6)).floor().clamp(
      1,
      groups.visibleLimit,
    );
    final tileWidth = (width - 6 * (columns - 1)) / columns;
    final l10n = AppLocalizations.of(context);
    final own = factionCode == groups.ownFactionCode;
    final id = own ? 'own' : 'opposing';
    final players = own ? groups.ownPlayers : groups.opposingPlayers;
    final total = own ? groups.ownTotal : groups.opposingTotal;
    final factionName =
        factionCode == 1
            ? l10n.factionElyosPlural
            : l10n.factionAsmodiansPlural;
    final title =
        own ? l10n.ownFaction(factionName) : l10n.opposingFaction(factionName);
    return SizedBox(
      key: ValueKey('${watch ? 'watch' : 'raid'}-faction-$factionCode'),
      width: width,
      child: Column(
        key: ValueKey('faction-group-$id'),
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _header(
            context,
            id: id,
            factionCode: factionCode,
            title: title,
            displayed: players.length,
            total: total,
            compact: true,
          ),
          if (!watch)
            if (players.isEmpty)
              _empty(context)
            else
              Wrap(
                key: ValueKey('raid-grid-$factionCode'),
                spacing: 6,
                runSpacing: 2,
                children: [
                  for (final contact in players)
                    SizedBox(
                      key: ValueKey('raid-cell-${contact.key}'),
                      width: tileWidth,
                      child: PlayerRow(
                        key: ValueKey(contact.key),
                        contact: contact,
                      ),
                    ),
                ],
              ),
        ],
      ),
    );
  }

  Widget _group(
    BuildContext context, {
    required String id,
    required int factionCode,
    required String title,
    required List<RadarContact> players,
    required int total,
  }) {
    final rowIndices = <Key, int>{
      for (var index = 0; index < players.length; index++)
        ValueKey(players[index].key): index * 2,
    };
    return SliverMainAxisGroup(
      key: ValueKey('faction-group-$id'),
      slivers: [
        SliverToBoxAdapter(
          child: _header(
            context,
            id: id,
            factionCode: factionCode,
            title: title,
            displayed: players.length,
            total: total,
          ),
        ),
        if (players.isEmpty)
          SliverToBoxAdapter(child: _empty(context))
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

  Widget _empty(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 16),
    child: Text(
      AppLocalizations.of(context).emptyPlayers,
      style: Theme.of(context).textTheme.bodyMedium?.copyWith(
        color: Theme.of(context).colorScheme.onSurfaceVariant,
      ),
    ),
  );

  Widget _header(
    BuildContext context, {
    required String id,
    required int factionCode,
    required String title,
    required int displayed,
    required int total,
    bool compact = false,
  }) {
    final l10n = AppLocalizations.of(context);
    final denominator =
        total > groups.visibleLimit ? total : groups.visibleLimit;
    final countDescription =
        watch
            ? l10n.trackedPlayers(total)
            : l10n.groupCountDescription(displayed, total, groups.visibleLimit);
    final countColor =
        total > 30
            ? const Color(0xffff5252)
            : total > RadarGroupedList.perFactionLimit
            ? const Color(0xff69f0ae)
            : null;
    return Padding(
      padding: EdgeInsets.symmetric(
        vertical:
            watch
                ? 0
                : compact
                ? 4
                : 8,
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          FactionMarker(
            key: ValueKey('faction-title-$id'),
            factionCode: factionCode,
            label: title,
          ),
          const Spacer(),
          _soundButton(context, factionCode),
          Tooltip(
            message: countDescription,
            excludeFromSemantics: true,
            child: Text(
              watch ? '$total' : l10n.groupCount(displayed, denominator),
              key: ValueKey('faction-count-$id'),
              semanticsLabel: countDescription,
              style: Theme.of(
                context,
              ).textTheme.titleMedium?.copyWith(color: countColor),
            ),
          ),
        ],
      ),
    );
  }

  Widget _soundButton(BuildContext context, int factionCode) {
    final l10n = AppLocalizations.of(context);
    final faction = factionCode == 1 ? l10n.factionElyos : l10n.factionAsmodian;
    final enabled = factionCode == 1 ? elySoundEnabled : asmoSoundEnabled;
    final VoidCallback? onPressed =
        canChangeSound
            ? () => onFactionSoundChanged(factionCode, !enabled)
            : null;
    return Tooltip(
      message:
          enabled
              ? l10n.muteFactionSound(faction)
              : l10n.enableFactionSound(faction),
      excludeFromSemantics: true,
      child: Semantics(
        key: ValueKey('faction-sound-semantics-$factionCode'),
        label: l10n.factionSound(faction),
        value: enabled ? l10n.soundEnabled : l10n.soundDisabled,
        button: true,
        enabled: canChangeSound,
        toggled: enabled,
        onTap: onPressed,
        child: ExcludeSemantics(
          child: SizedBox.square(
            dimension: 28,
            child: IconButton(
              key: ValueKey('faction-sound-$factionCode'),
              onPressed: onPressed,
              icon: Icon(
                enabled ? Icons.volume_up : Icons.volume_off,
                size: 20,
              ),
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints.tightFor(width: 28, height: 28),
              style: IconButton.styleFrom(
                minimumSize: const Size.square(28),
                maximumSize: const Size.square(28),
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
              ),
            ),
          ),
        ),
      ),
    );
  }
}
