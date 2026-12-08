import 'package:a2_ef_radar/app/theme/app_theme.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/l10n/generated/app_localizations.dart';
import 'package:a2_ef_radar/shared/ui/atoms/faction_marker.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

const classPresentation = <RadarClass, (Color, String)>{
  RadarClass.gladiator: (Color(0xff22899b), 'Gladiateur'),
  RadarClass.templar: (Color(0xff596aaa), 'Templier'),
  RadarClass.ranger: (Color(0xff4b9361), 'Rôdeur'),
  RadarClass.assassin: (Color(0xff679343), 'Assassin'),
  RadarClass.sorcerer: (Color(0xff6e5ba6), 'Sorcier'),
  RadarClass.cleric: (Color(0xffa98d37), 'Clerc'),
  RadarClass.elementalist: (Color(0xff8e4ba0), 'Spiritualiste'),
  RadarClass.chanter: (Color(0xffa76b34), 'Aède'),
  RadarClass.fighter: (Color(0xffc78480), 'Pugiliste'),
};

RadarContact contact(RadarClass characterClass, {String name = 'Петоводка'}) =>
    RadarContact(
      key: 'test/1/1',
      entityId: 1,
      name: name,
      factionCode: 1,
      classCode: null,
      characterClass: characterClass,
      lastAppearanceSequence: 1,
    );

Widget harness(
  Widget child, {
  double scale = 1,
  double width = 240,
  String locale = 'fr',
}) => MaterialApp(
  theme: buildAppTheme(),
  locale: Locale(locale),
  localizationsDelegates: AppLocalizations.localizationsDelegates,
  supportedLocales: AppLocalizations.supportedLocales,
  builder:
      (context, child) => MediaQuery(
        data: MediaQuery.of(
          context,
        ).copyWith(textScaler: TextScaler.linear(scale)),
        child: child!,
      ),
  home: Scaffold(
    body: Align(
      alignment: Alignment.topLeft,
      child: SizedBox(width: width, child: child),
    ),
  ),
);

void main() {
  test('class palette covers exactly the nine known keys', () {
    expect(
      radarClassBackgrounds.keys.toSet(),
      RadarClass.values
          .where((value) => value != RadarClass.unknown)
          .map((value) => value.name)
          .toSet(),
    );
    for (final entry in classPresentation.entries) {
      final background = radarClassBackgrounds[entry.key.name]!;
      expect(background, entry.value.$1);
    }
  });

  for (final entry in classPresentation.entries) {
    testWidgets(
      'renders compact ${entry.key.name} with a dark-to-class gradient and bold white name',
      (tester) async {
        final semantics = tester.ensureSemantics();
        try {
          await tester.pumpWidget(
            harness(PlayerRow(contact: contact(entry.key))),
          );
          await tester.pumpAndSettle();
          final image = tester.widget<Image>(find.byType(Image));
          expect(
            (image.image as AssetImage).assetName,
            'assets/icons/classes/${entry.key.name}.png',
          );
          final box = tester.widget<Container>(
            find.descendant(
              of: find.byType(PlayerRow),
              matching: find.byType(Container),
            ),
          );
          final gradient =
              (box.decoration! as BoxDecoration).gradient! as LinearGradient;
          expect(gradient.begin, Alignment.centerLeft);
          expect(gradient.end, Alignment.centerRight);
          expect(gradient.colors.last, entry.value.$1);
          expect(
            gradient.colors.first.computeLuminance(),
            lessThan(gradient.colors.last.computeLuminance()),
          );
          final name = tester.widget<Text>(find.text('Петоводка'));
          expect(name.style!.color, Colors.white);
          expect(name.style!.fontWeight, FontWeight.w700);
          expect(
            tester.getSize(find.byType(PlayerRow)).height,
            closeTo(28, 0.01),
          );
          expect(tester.getSize(find.byType(Image)), const Size(20, 20));
          expect(find.text('Петоводка'), findsOneWidget);
          expect(find.text(entry.value.$2), findsNothing);
          final description = 'Петоводка — ${entry.value.$2}';
          expect(
            tester.widget<Tooltip>(find.byType(Tooltip)).message,
            description,
          );
          expect(find.bySemanticsLabel(description), findsOneWidget);
          expect(tester.takeException(), isNull);
        } finally {
          semantics.dispose();
        }
      },
    );
  }

  testWidgets('unknown class stays neutral and uses a generic icon', (
    tester,
  ) async {
    final semantics = tester.ensureSemantics();
    try {
      await tester.pumpWidget(
        harness(PlayerRow(contact: contact(RadarClass.unknown))),
      );
      await tester.pumpAndSettle();
      expect(find.byType(Image), findsNothing);
      final name = tester.widget<Text>(find.text('Петоводка'));
      expect(name.style!.color, Colors.white);
      expect(name.style!.fontWeight, FontWeight.w700);
      expect(find.byIcon(Icons.help_outline), findsOneWidget);
      final box = tester.widget<Container>(
        find.descendant(
          of: find.byType(PlayerRow),
          matching: find.byType(Container),
        ),
      );
      expect(
        ((box.decoration! as BoxDecoration).gradient! as LinearGradient)
            .colors
            .last,
        buildAppTheme().colorScheme.surfaceContainer,
      );
      expect(
        find.bySemanticsLabel('Петоводка — Classe inconnue'),
        findsOneWidget,
      );
    } finally {
      semantics.dispose();
    }
  });

  testWidgets('long UTF8 name truncates visually and grows with text scaling', (
    tester,
  ) async {
    const name = 'Петоводка — Élémentaliste — 玩家名稱 très long';
    final player = contact(RadarClass.elementalist, name: name);
    final semantics = tester.ensureSemantics();
    try {
      await tester.pumpWidget(harness(PlayerRow(contact: player), width: 120));
      await tester.pumpAndSettle();
      final text = tester.widget<Text>(find.text(name));
      expect(text.maxLines, 1);
      expect(text.overflow, TextOverflow.ellipsis);
      final normalHeight = tester.getSize(find.byType(PlayerRow)).height;
      expect(normalHeight, closeTo(28, 0.01));
      await tester.pumpWidget(
        harness(PlayerRow(contact: player), width: 120, scale: 2),
      );
      await tester.pumpAndSettle();
      expect(
        tester.getSize(find.byType(PlayerRow)).height,
        greaterThan(normalHeight),
      );
      expect(find.bySemanticsLabel('$name — Spiritualiste'), findsOneWidget);
      expect(
        tester.widget<Tooltip>(find.byType(Tooltip)).message,
        '$name — Spiritualiste',
      );
      expect(tester.takeException(), isNull);
    } finally {
      semantics.dispose();
    }
  });

  testWidgets('class description uses the requested locale', (tester) async {
    await tester.pumpWidget(
      harness(
        PlayerRow(contact: contact(RadarClass.elementalist)),
        locale: 'en',
      ),
    );
    await tester.pumpAndSettle();
    expect(
      tester.widget<Tooltip>(find.byType(Tooltip)).message,
      'Петоводка — Spiritmaster',
    );
  });

  for (final entry in {1: 'elyos', 2: 'asmodian'}.entries) {
    testWidgets(
      'faction ${entry.key} has a short tooltip and keeps the full accessible label',
      (tester) async {
        final semantics = tester.ensureSemantics();
        try {
          final description =
              entry.key == 1
                  ? 'Faction adverse — Élyséens'
                  : 'Ma faction — Asmodiens';
          await tester.pumpWidget(
            harness(
              Align(
                alignment: Alignment.centerLeft,
                child: FactionMarker(
                  factionCode: entry.key,
                  label: description,
                ),
              ),
            ),
          );
          await tester.pumpAndSettle();
          final image = tester.widget<Image>(find.byType(Image));
          expect(
            (image.image as AssetImage).assetName,
            'assets/icons/factions/${entry.value}.webp',
          );
          expect(
            tester.getSize(find.byType(FactionMarker)),
            const Size(28, 28),
          );
          expect(image.color, isNull);
          expect(image.colorBlendMode, isNull);
          expect(image.filterQuality, FilterQuality.high);
          final crop = tester.widget<FittedBox>(
            find.descendant(
              of: find.byType(FactionMarker),
              matching: find.byType(FittedBox),
            ),
          );
          expect(crop.clipBehavior, Clip.hardEdge);
          expect(crop.fit, BoxFit.none);
          expect(tester.getSize(find.byType(Image)).width, greaterThan(28));
          expect(tester.getSize(find.byType(Image)).height, greaterThan(28));
          expect(
            tester.widget<Tooltip>(find.byType(Tooltip)).message,
            entry.key == 1 ? 'Ely' : 'Asmo',
          );
          expect(find.text(description), findsNothing);
          expect(find.bySemanticsLabel(description), findsOneWidget);
          expect(tester.takeException(), isNull);
        } finally {
          semantics.dispose();
        }
      },
    );
  }

  testWidgets('unknown faction has a localized fallback and explicit size', (
    tester,
  ) async {
    await tester.pumpWidget(
      harness(
        const Align(
          alignment: Alignment.centerLeft,
          child: FactionMarker(factionCode: 99, size: 24),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byType(Image), findsNothing);
    expect(find.byIcon(Icons.help_outline), findsOneWidget);
    expect(tester.getSize(find.byType(FactionMarker)), const Size(24, 24));
    expect(
      tester.widget<Tooltip>(find.byType(Tooltip)).message,
      'Faction inconnue',
    );
    expect(tester.takeException(), isNull);
  });
}
