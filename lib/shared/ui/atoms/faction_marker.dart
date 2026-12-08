import 'package:flutter/material.dart';

import '../../../l10n/generated/app_localizations.dart';

class FactionMarker extends StatelessWidget {
  const FactionMarker({
    super.key,
    required this.factionCode,
    this.label,
    this.size = 28,
  }) : assert(size > 0);

  final int? factionCode;
  final String? label;
  final double size;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    // Crop around each symbol rather than shrinking its surrounding halo.
    final (
      defaultLabel,
      asset,
      zoom,
      verticalAlignment,
    ) = switch (factionCode) {
      1 => (l10n.factionElyos, 'assets/icons/factions/elyos.webp', 1.5, 0.35),
      2 => (
        l10n.factionAsmodian,
        'assets/icons/factions/asmodian.webp',
        1.8,
        0.25,
      ),
      _ => (l10n.factionUnknown, null, 1.0, 0.0),
    };
    final description = label ?? defaultLabel;
    final fallback = Icon(
      Icons.help_outline,
      size: size,
      color: Theme.of(context).colorScheme.onSurfaceVariant,
    );
    return Tooltip(
      message: defaultLabel,
      excludeFromSemantics: true,
      child: Semantics(
        label: description,
        image: true,
        child: ExcludeSemantics(
          child: SizedBox.square(
            dimension: size,
            child:
                asset == null
                    ? fallback
                    : FittedBox(
                      fit: BoxFit.none,
                      alignment: Alignment(0, verticalAlignment),
                      clipBehavior: Clip.hardEdge,
                      child: Image.asset(
                        asset,
                        width: size * zoom,
                        height: size * zoom,
                        fit: BoxFit.contain,
                        filterQuality: FilterQuality.high,
                        excludeFromSemantics: true,
                        errorBuilder: (context, error, stackTrace) => fallback,
                      ),
                    ),
          ),
        ),
      ),
    );
  }
}
