import 'dart:async';
import 'dart:io' show Platform;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:intl/intl.dart';

import '../../../app/theme/app_theme.dart';
import '../../../app/window_layout.dart';
import '../../../features/radar/domain/models/radar_contact.dart';
import '../../../l10n/generated/app_localizations.dart';
import 'player_distance.dart';

class PlayerRow extends StatelessWidget {
  const PlayerRow({super.key, required this.contact, this.frozenAt});
  final RadarContact contact;
  final double? frozenAt;

  static String classLabel(RadarClass value, AppLocalizations l10n) =>
      switch (value) {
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

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, constraints) => _buildRow(context, constraints.maxWidth),
  );

  Widget _buildRow(BuildContext context, double width) {
    final adaptive =
        width < radarMinimumCardWidth + (contact.distance == null ? 0 : 44) ||
        MediaQuery.textScalerOf(context).scale(13) > 13 * 1.3;
    final l10n = AppLocalizations.of(context);
    final theme = Theme.of(context);
    final classLabel = PlayerRow.classLabel(contact.characterClass, l10n);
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
        child:
            frozenAt != null
                ? child
                : _ActivityPulse(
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
          if (contact.distance != null) ...[
            SizedBox(
              width: 40,
              child:
                  key == 'cp'
                      ? PlayerDistance(
                        distance: contact.distance!,
                        frozenAt: frozenAt,
                      )
                      : null,
            ),
            const SizedBox(width: 4),
          ],
          Tooltip(
            message: label,
            excludeFromSemantics: true,
            child: Image.asset(
              'assets/icons/stats/$key.png',
              key: ValueKey('appearance-$key-icon'),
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
          if (appearance == null) ...[
            if (contact.distance != null) ...[
              const SizedBox(width: 4),
              SizedBox(
                width: 40,
                child: PlayerDistance(
                  distance: contact.distance!,
                  frozenAt: frozenAt,
                ),
              ),
            ],
            flightIndicator,
            combatIndicator,
          ],
        ],
      ),
    );
    final buffs = Tooltip(
      message: l10n.appearanceBuffsNotice,
      excludeFromSemantics: true,
      child: Text(
        buffLabel,
        key: const ValueKey('appearance-buff-count'),
        maxLines: adaptive ? null : 1,
        overflow: adaptive ? null : TextOverflow.ellipsis,
        style: detailStyle.copyWith(fontWeight: FontWeight.w700),
      ),
    );
    final snapshot = Text(
      l10n.appearanceAt,
      maxLines: adaptive ? null : 1,
      overflow: adaptive ? null : TextOverflow.ellipsis,
      style: detailStyle.copyWith(fontSize: 10),
    );
    final secondary =
        adaptive
            ? Wrap(spacing: 8, runSpacing: 2, children: [buffs, snapshot])
            : Row(
              children: [
                Flexible(child: buffs),
                const SizedBox(width: 8),
                Flexible(child: snapshot),
              ],
            );
    final stats = Column(
      mainAxisSize: MainAxisSize.min,
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      crossAxisAlignment: CrossAxisAlignment.start,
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
          appearance?.gs?.toString() ?? l10n.appearanceUnknown,
          appearance?.gs == null
              ? detailStyle
              : detailStyle.copyWith(fontWeight: FontWeight.w700),
          combatIndicator,
        ),
      ],
    );
    final identityDetails = Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [identity, const SizedBox(height: 2), secondary],
    );
    final loss = _healthLossFraction(contact);
    final row = _PlayerDetails(
      message: description,
      live: frozenAt == null,
      child: Semantics(
        container: true,
        label: description,
        child: ExcludeSemantics(
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: 28),
            child: Stack(
              children: [
                Positioned.fill(
                  child: IgnorePointer(
                    child: ClipRect(
                      key: const ValueKey('health-background-clip'),
                      clipper: _HealthBackgroundClipper(loss ?? 0),
                      child: Container(
                        key: const ValueKey('health-background'),
                        decoration: BoxDecoration(
                          gradient: radarClassGradient(background),
                          borderRadius: BorderRadius.circular(4),
                        ),
                      ),
                    ),
                  ),
                ),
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
                          : adaptive
                          ? Column(
                            mainAxisSize: MainAxisSize.min,
                            crossAxisAlignment: CrossAxisAlignment.stretch,
                            children: [
                              identityDetails,
                              const SizedBox(height: 2),
                              stats,
                            ],
                          )
                          : IntrinsicHeight(
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.stretch,
                              children: [
                                Expanded(flex: 3, child: identityDetails),
                                const SizedBox(width: 8),
                                SizedBox(
                                  width: contact.distance == null ? 84 : 128,
                                  child: stats,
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
    return contact.distance == null
        ? row
        : PlayerDistanceSemantics(
          distance: contact.distance!,
          frozenAt: frozenAt,
          child: row,
        );
  }
}

// The existing Flutter tooltip remains available when the window has no
// space on either side. Its text also supplies the accessible row description.
class _PlayerDetails extends StatefulWidget {
  const _PlayerDetails({
    required this.message,
    required this.live,
    required this.child,
  });

  final String message;
  final bool live;
  final Widget child;

  @override
  State<_PlayerDetails> createState() => _PlayerDetailsState();
}

class _PlayerDetailsState extends State<_PlayerDetails> {
  static const _channel = MethodChannel('a2_pigeon_radar/player_tooltip');
  static int _sequence = 0;
  final _fallback = GlobalKey<TooltipState>();
  int? _active;
  bool _internal = false;

  Future<void> _show() async {
    final box = context.findRenderObject() as RenderBox?;
    if (box == null || !box.hasSize) return;
    final id = _active = ++_sequence;
    final center = box.localToGlobal(box.size.center(Offset.zero));
    try {
      final shown = await _channel.invokeMethod<bool>('show', {
        'id': id,
        'text': widget.message,
        'centerY': center.dy * View.of(context).devicePixelRatio,
      });
      if (shown == true) return;
    } on PlatformException {
      // The detail text is still available in Flutter.
    } on MissingPluginException {
      // Older Windows host.
    }
    if (mounted && _active == id) {
      _internal = _fallback.currentState?.ensureTooltipVisible() ?? false;
    }
  }

  void _hide() {
    final id = _active;
    _active = null;
    if (id == null) return;
    if (_internal) {
      Tooltip.dismissAllToolTips();
      _internal = false;
    }
    unawaited(
      _channel.invokeMethod<void>('hide', id).catchError((Object _) {}),
    );
  }

  @override
  void didUpdateWidget(_PlayerDetails oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!widget.live) {
      _hide();
    } else if (_active != null &&
        !_internal &&
        widget.message != oldWidget.message) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && _active != null) unawaited(_show());
      });
    }
  }

  @override
  void dispose() {
    _hide();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (!widget.live) return widget.child;
    if (!Platform.isWindows) {
      return Tooltip(
        message: widget.message,
        excludeFromSemantics: true,
        child: widget.child,
      );
    }
    return _DetailRegion(
      onEnter: (_) => unawaited(_show()),
      onExit: (_) => _hide(),
      child: Stack(
        children: [
          Positioned.fill(
            child: IgnorePointer(
              child: Tooltip(
                key: _fallback,
                message: widget.message,
                excludeFromSemantics: true,
                child: const SizedBox.expand(),
              ),
            ),
          ),
          widget.child,
        ],
      ),
    );
  }
}

// Let a nested hover target (rank, distance, CP, etc.) handle its own tooltip.
class _DetailRegion extends MouseRegion {
  const _DetailRegion({super.onEnter, super.onExit, super.child});

  @override
  RenderMouseRegion createRenderObject(BuildContext context) =>
      _RenderDetailRegion(onEnter: onEnter, onExit: onExit);
}

class _RenderDetailRegion extends RenderMouseRegion {
  _RenderDetailRegion({super.onEnter, super.onExit});

  @override
  bool hitTest(BoxHitTestResult result, {required Offset position}) {
    if (!size.contains(position)) return false;
    final count = result.path.length;
    hitTestChildren(result, position: position);
    if (!result.path
        .skip(count)
        .any((entry) => entry.target is RenderMouseRegion)) {
      result.add(BoxHitTestEntry(this, position));
    }
    return true;
  }
}

// Clip only the full-width background; content and gradient scale stay intact.
class _HealthBackgroundClipper extends CustomClipper<Rect> {
  const _HealthBackgroundClipper(this.loss);

  final double loss;

  @override
  Rect getClip(Size size) =>
      Rect.fromLTWH(0, 0, size.width * (1 - loss), size.height);

  @override
  bool shouldReclip(_HealthBackgroundClipper oldClipper) =>
      loss != oldClipper.loss;
}

// Only a coherent confirmed pair can paint lost health. A newer unknown
// observation deliberately prevents falling back to an old appearance.
double? _healthLossFraction(RadarContact contact) {
  final health = contact.health;
  final appearance = contact.appearance;
  final hpText = health != null ? health.hp : appearance?.hp;
  final maxText = health != null ? health.hpMax : appearance?.hpMax;
  final percent = health != null ? health.hpPercent : appearance?.hpPercent;
  if (hpText == null ||
      maxText == null ||
      percent == null ||
      !percent.isFinite ||
      percent < 0 ||
      percent > 100) {
    return null;
  }
  final hp = BigInt.tryParse(hpText);
  final maximum = BigInt.tryParse(maxText);
  if (hp == null ||
      maximum == null ||
      maximum <= BigInt.zero ||
      hp < BigInt.zero ||
      hp > maximum) {
    return null;
  }
  return (maximum - hp).toDouble() / maximum.toDouble();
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
