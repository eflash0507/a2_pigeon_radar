import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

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
    final appearance = contact.appearance;
    final health = contact.health;
    final rank = appearance?.pvpRankCode;
    final knownRank = rank != null && rank >= 1 && rank <= 19;
    final rankName = l10n.appearanceRankName('g$rank');
    final number = NumberFormat('0.#', l10n.localeName);
    final percent = health != null ? health.hpPercent : appearance?.hpPercent;
    final currentHp = health?.hp;
    final hpValue =
        percent != null
            ? number.format(percent)
            : currentHp ?? l10n.appearanceUnknown;
    final hpLabel = l10n.appearanceHp(percent == null ? hpValue : '$hpValue %');
    final cp = appearance?.cp;
    // Round at 100 CP without losing precision or overflowing the raw i64.
    final cpTenths = cp == null ? null : cp ~/ 100 + (cp % 100 >= 50 ? 1 : 0);
    final cpValue =
        cpTenths == null
            ? l10n.appearanceUnknown
            : '${cpTenths ~/ 10}${number.symbols.DECIMAL_SEP}${cpTenths % 10} K';
    final buffLabel =
        appearance?.buffCount == null
            ? l10n.appearanceBuffsUnknown
            : l10n.appearanceBuffs(appearance!.buffCount!);
    final activity = contact.activity;
    // A present unknown state must not revive an older appearance value.
    final flying =
        activity != null
            ? activity.isFlying == true
            : appearance?.flyingAtAppearance ?? false;
    final combat = activity != null ? activity.inCombat : appearance?.inCombat;
    final flightLabel =
        activity != null
            ? switch (activity.isFlying) {
              true => l10n.activityFlying,
              false => l10n.activityNotFlying,
              null => l10n.activityFlightUnknown,
            }
            : flying
            ? l10n.appearanceFlying
            : l10n.appearanceFlightUnknown;
    final combatLabel =
        activity != null
            ? switch (combat) {
              true => l10n.activityInCombat,
              false => l10n.activityOutOfCombat,
              null => l10n.activityCombatUnknown,
            }
            : switch (combat) {
              true => l10n.appearanceInCombat,
              false => l10n.appearanceOutOfCombat,
              null => l10n.appearanceCombatUnknown,
            };
    final description = [
      '${contact.name} — $classLabel',
      if (appearance != null) ...[
        l10n.appearanceNotice,
        l10n.appearanceRank(rankName),
        l10n.appearanceCp(appearance.cp?.toString() ?? l10n.appearanceUnknown),
        l10n.appearanceGs(appearance.gs?.toString() ?? l10n.appearanceUnknown),
        if (health == null) ...[
          hpLabel,
          l10n.appearanceHpPair(
            appearance.hp ?? l10n.appearanceUnknown,
            appearance.hpMax ?? l10n.appearanceUnknown,
          ),
          if (percent != null && percent > 100) l10n.appearanceHpAboveMax,
        ],
        '$buffLabel — ${l10n.appearanceBuffsNotice}',
        if (appearance.level != null)
          l10n.appearanceLevel(appearance.level.toString()),
        if (appearance.conquerorLevel != null)
          l10n.appearanceConquerorLevel(appearance.conquerorLevel.toString()),
        if (appearance.guildName != null && appearance.guildName!.isNotEmpty)
          l10n.appearanceGuild(appearance.guildName!),
        if (appearance.position case final point?)
          l10n.appearancePosition(
            point.x.toString(),
            point.y.toString(),
            point.z.toString(),
          ),
      ],
      if (health != null) ...[
        l10n.healthNotice,
        hpLabel,
        l10n.appearanceHpPair(
          health.hp ?? l10n.appearanceUnknown,
          health.hpMax ?? l10n.appearanceUnknown,
        ),
        if (health.hpPercent != null)
          l10n.healthPercentageNotice
        else if (health.hp == null)
          l10n.healthCurrentUnknown
        else if (health.hpMax == null || health.hpMax == '0')
          l10n.healthMaximumUnavailable
        else if (health.exceedsMaximum)
          l10n.healthInconsistent,
      ],
      if (appearance != null || activity != null) ...[flightLabel, combatLabel],
    ].join('\n');
    final fallback = Icon(Icons.help_outline, size: 20, color: foreground);
    final detailStyle = theme.textTheme.bodySmall!.copyWith(
      fontSize: 11,
      height: 1.2,
      color: foreground,
    );
    Widget stateIcon(String key, IconData icon, String label, Color color) {
      return Tooltip(
        message: label,
        excludeFromSemantics: true,
        child: Icon(icon, key: ValueKey(key), size: 12, color: color),
      );
    }

    Widget activitySlot(String name, bool? active, Widget? child) => SizedBox(
      key: ValueKey('activity-$name-slot'),
      width: appearance != null || child != null ? 16 : 0,
      child: Center(
        heightFactor: 1,
        child: _ActivityPulse(
          observation: (contact.key, contact.lastAppearanceSequence),
          active: active,
          child: child ?? const SizedBox.shrink(),
        ),
      ),
    );
    final flightIndicator = activitySlot(
      'flight',
      activity?.isFlying,
      flying
          ? stateIcon(
            'appearance-flight',
            Icons.flight,
            flightLabel,
            const Color(0xff34f1ee),
          )
          : null,
    );
    final combatIndicator = activitySlot(
      'combat',
      activity?.inCombat,
      combat == null
          ? null
          : stateIcon(
            'appearance-combat',
            combat ? Icons.sports_martial_arts : Icons.shield_outlined,
            combatLabel,
            combat ? const Color(0xffff5252) : foreground,
          ),
    );

    Widget stat(
      String key,
      String label,
      String value,
      TextStyle style,
      Widget indicator,
    ) {
      return Row(
        children: [
          indicator,
          Tooltip(
            message: label,
            excludeFromSemantics: true,
            child: Image.asset(
              'assets/icons/stats/$key.png',
              width: 14,
              height: 14,
              fit: BoxFit.contain,
              filterQuality: FilterQuality.high,
              color: key == 'gs' ? const Color(0xffeeeeee) : null,
              colorBlendMode: key == 'gs' ? BlendMode.srcIn : null,
              excludeFromSemantics: true,
              errorBuilder:
                  (context, error, stackTrace) => SizedBox(
                    width: 14,
                    height: 14,
                    child: Text(
                      label,
                      style: detailStyle.copyWith(fontSize: 9),
                    ),
                  ),
            ),
          ),
          const SizedBox(width: 3),
          Expanded(
            child: Text(
              value,
              key: ValueKey('appearance-$key-value'),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: style,
            ),
          ),
        ],
      );
    }

    final identity = ConstrainedBox(
      constraints: const BoxConstraints(minHeight: 20),
      child: Row(
        children: [
          Flexible(
            flex: 4,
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
          if (appearance != null || health != null) ...[
            const SizedBox(width: 4),
            Flexible(
              flex: 3,
              child: Text.rich(
                TextSpan(
                  style:
                      percent == null && currentHp == null
                          ? null
                          : const TextStyle(
                            color: radarHpValueForeground,
                            fontWeight: FontWeight.w700,
                          ),
                  children: [
                    TextSpan(text: l10n.appearanceHp('')),
                    TextSpan(text: hpValue),
                    if (percent != null) const TextSpan(text: ' %'),
                  ],
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: detailStyle,
              ),
            ),
          ],
          if (appearance == null) ...[flightIndicator, combatIndicator],
        ],
      ),
    );
    return Tooltip(
      message: description,
      excludeFromSemantics: true,
      child: Semantics(
        container: true,
        label: description,
        child: ExcludeSemantics(
          child: Container(
            constraints: const BoxConstraints(minHeight: 28),
            decoration: BoxDecoration(
              gradient: radarClassGradient(background),
              borderRadius: BorderRadius.circular(4),
            ),
            child: Stack(
              children: [
                Padding(
                  // Reserve full-height class and rank slots, even if unknown.
                  padding: EdgeInsets.fromLTRB(
                    46,
                    3,
                    appearance == null ? 6 : 46,
                    3,
                  ),
                  child:
                      appearance == null
                          ? identity
                          : IntrinsicHeight(
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                Expanded(
                                  flex: 3,
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    crossAxisAlignment:
                                        CrossAxisAlignment.stretch,
                                    children: [
                                      identity,
                                      const SizedBox(height: 2),
                                      Row(
                                        children: [
                                          Flexible(
                                            child: Tooltip(
                                              message:
                                                  l10n.appearanceBuffsNotice,
                                              excludeFromSemantics: true,
                                              child: Text(
                                                buffLabel,
                                                key: const ValueKey(
                                                  'appearance-buff-count',
                                                ),
                                                maxLines: 1,
                                                overflow: TextOverflow.ellipsis,
                                                style: detailStyle.copyWith(
                                                  fontWeight: FontWeight.w700,
                                                ),
                                              ),
                                            ),
                                          ),
                                          const SizedBox(width: 8),
                                          Flexible(
                                            child: Text(
                                              l10n.appearanceAt,
                                              maxLines: 1,
                                              overflow: TextOverflow.ellipsis,
                                              style: detailStyle.copyWith(
                                                fontSize: 10,
                                              ),
                                            ),
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),
                                ),
                                const SizedBox(width: 8),
                                SizedBox(
                                  width: 84,
                                  child: Column(
                                    mainAxisAlignment:
                                        MainAxisAlignment.spaceBetween,
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      stat(
                                        'cp',
                                        l10n.appearanceCp('').trim(),
                                        cpValue,
                                        cp == null
                                            ? detailStyle
                                            : detailStyle.copyWith(
                                              color: radarCpValueForeground,
                                              fontWeight: FontWeight.w700,
                                            ),
                                        flightIndicator,
                                      ),
                                      stat(
                                        'gs',
                                        l10n.appearanceGs('').trim(),
                                        appearance.gs?.toString() ??
                                            l10n.appearanceUnknown,
                                        appearance.gs == null
                                            ? detailStyle
                                            : detailStyle.copyWith(
                                              fontWeight: FontWeight.w700,
                                            ),
                                        combatIndicator,
                                      ),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          ),
                ),
                Positioned(
                  left: 0,
                  top: 0,
                  bottom: 0,
                  width: 40,
                  child:
                      knownClass
                          ? Image.asset(
                            'assets/icons/classes/${contact.characterClass.name}.png',
                            fit: BoxFit.contain,
                            filterQuality: FilterQuality.high,
                            excludeFromSemantics: true,
                            errorBuilder:
                                (context, error, stackTrace) =>
                                    FittedBox(child: fallback),
                          )
                          : FittedBox(child: fallback),
                ),
                if (knownRank)
                  Positioned(
                    right: 0,
                    top: 0,
                    bottom: 0,
                    width: 40,
                    child: Tooltip(
                      message: rankName,
                      excludeFromSemantics: true,
                      child: Image.asset(
                        'assets/icons/ranks/grade_${rank.toString().padLeft(2, '0')}.webp',
                        fit: BoxFit.contain,
                        filterQuality: FilterQuality.high,
                        excludeFromSemantics: true,
                        errorBuilder:
                            (context, error, stackTrace) =>
                                const SizedBox.shrink(),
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

// Presentation only: one pulse for a known activation of the same observation.
// Initial/unknown states and new appearances never imply an observed transition.
class _ActivityPulse extends StatefulWidget {
  const _ActivityPulse({
    required this.observation,
    required this.active,
    required this.child,
  });

  final (String, int) observation;
  final bool? active;
  final Widget child;

  @override
  State<_ActivityPulse> createState() => _ActivityPulseState();
}

class _ActivityPulseState extends State<_ActivityPulse>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  late final Animation<double> _scale;
  bool _enabled = false;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 600),
    );
    _scale = TweenSequence<double>([
      TweenSequenceItem(tween: Tween(begin: 1.0, end: 1.3), weight: 1),
      TweenSequenceItem(tween: Tween(begin: 1.3, end: 1.0), weight: 1),
    ]).animate(_controller);
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _enabled =
        !MediaQuery.disableAnimationsOf(context) && TickerMode.of(context);
    if (!_enabled) _controller.reset();
  }

  @override
  void didUpdateWidget(covariant _ActivityPulse oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.observation != oldWidget.observation || widget.active != true) {
      _controller.reset();
    } else if (_enabled && oldWidget.active == false) {
      _controller.forward(from: 0);
    }
  }

  @override
  Widget build(BuildContext context) =>
      ScaleTransition(scale: _scale, child: widget.child);

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }
}
