import 'package:flutter/material.dart';

import '../../../app/theme/app_theme.dart';
import '../../../features/radar/domain/models/radar_contact.dart';
import '../../../l10n/generated/app_localizations.dart';

class PlayerRow extends StatelessWidget {
  const PlayerRow({super.key, required this.contact});
  final RadarContact contact;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final theme = Theme.of(context);
    final classLabel = switch (contact.characterClass) {
      RadarClass.gladiator => l10n.classGladiator,
      RadarClass.templar => l10n.classTemplar,
      RadarClass.ranger => l10n.classRanger,
      RadarClass.assassin => l10n.classAssassin,
      RadarClass.elementalist => l10n.classElementalist,
      RadarClass.sorcerer => l10n.classSorcerer,
      RadarClass.cleric => l10n.classCleric,
      RadarClass.chanter => l10n.classChanter,
      RadarClass.fighter => l10n.classFighter,
      RadarClass.unknown => l10n.classUnknown,
    };
    final knownClass = contact.characterClass != RadarClass.unknown;
    final background = radarClassBackground(
      contact.characterClass.name,
      theme.colorScheme,
    );
    const foreground = radarPlayerForeground;
    final description = '${contact.name} — $classLabel';
    final fallback = Icon(Icons.help_outline, size: 20, color: foreground);
    return Tooltip(
      message: description,
      excludeFromSemantics: true,
      child: Semantics(
        container: true,
        label: description,
        child: ExcludeSemantics(
          child: Container(
            constraints: const BoxConstraints(minHeight: 28),
            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 3),
            decoration: BoxDecoration(
              gradient: radarClassGradient(background),
              borderRadius: BorderRadius.circular(4),
            ),
            child: Row(
              children: [
                SizedBox.square(
                  dimension: 20,
                  child:
                      knownClass
                          ? Image.asset(
                            'assets/icons/classes/${contact.characterClass.name}.png',
                            fit: BoxFit.contain,
                            excludeFromSemantics: true,
                            errorBuilder:
                                (context, error, stackTrace) => fallback,
                          )
                          : fallback,
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    contact.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: theme.textTheme.bodySmall?.copyWith(
                      fontSize: 13,
                      height: 1.2,
                      fontWeight: FontWeight.w700,
                      color: foreground,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
