import 'package:a2_ef_radar/app/theme/app_theme.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_appearance.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_health.dart';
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

RadarContact contact(
  RadarClass characterClass, {
  String name = 'Петоводка',
  RadarAppearance? appearance,
  ({bool? inCombat, bool? isFlying})? activity,
  RadarHealth? health,
}) => RadarContact(
  key: 'test/1/1',
  entityId: 1,
  name: name,
  factionCode: 1,
  classCode: null,
  characterClass: characterClass,
  lastAppearanceSequence: 1,
  appearance: appearance,
  activity: activity,
  health: health,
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
  const details = RadarAppearance(
    hp: '26811',
    hpMax: '24991',
    hpPercent: 100 * 26811 / 24991,
    cp: 122397,
    gs: 3428,
    pvpRankCode: 3,
    buffCount: 20,
    level: 45,
    conquerorLevel: 7,
    guildName: 'Guilde témoin',
    position: (x: 12.5, y: -4.25, z: 0.0),
  );

  for (final locale in ['fr', 'en']) {
    testWidgets(
      'received health takes priority and exposes honest fallbacks in $locale',
      (tester) async {
        double? originalHeight;
        for (final (hp, maximum, percent, expected)
            in <(String?, String?, num?, String)>[
              ('250', '1000', 25, '25 %'),
              ('0', '1000', 0, '0 %'),
              ('16764', null, null, '16764'),
              ('9223372036854775807', null, null, '9223372036854775807'),
              ('1', '0', null, '1'),
              (null, '1000', null, '—'),
              ('1001', '1000', null, '1001'),
              (null, null, null, '—'),
            ]) {
          final health = RadarHealth.fromJson({
            'hp': hp,
            'hpMax': maximum,
            'hpPercent': percent,
          });
          await tester.pumpWidget(
            harness(
              PlayerRow(
                contact: contact(
                  RadarClass.elementalist,
                  appearance: details,
                  health: health,
                  activity: (inCombat: true, isFlying: true),
                ),
              ),
              width: 326,
              locale: locale,
            ),
          );
          await tester.pumpAndSettle();
          final l10n = AppLocalizations.of(
            tester.element(find.byType(PlayerRow)),
          );
          final label = l10n.appearanceHp(expected);
          expect(find.text(label), findsOneWidget);
          expect(
            find.text(locale == 'fr' ? 'PV 107,3 %' : 'HP 107.3 %'),
            findsNothing,
          );
          originalHeight ??= tester.getSize(find.byType(PlayerRow)).height;
          expect(tester.getSize(find.byType(PlayerRow)).height, originalHeight);
          expect(find.text('20 buffs'), findsOneWidget);
          expect(find.text('3428'), findsOneWidget);
          expect(
            find.byKey(const ValueKey('appearance-flight')),
            findsOneWidget,
          );
          expect(find.byIcon(Icons.sports_martial_arts), findsOneWidget);
          final text = tester.widget<Text>(find.text(label));
          final hpSpan = text.textSpan! as TextSpan;
          final spans = hpSpan.children!.cast<TextSpan>();
          for (final span in spans) {
            expect(span.style, isNull); // Prefix, value and % inherit together.
          }
          if (hp != null) {
            expect(hpSpan.style!.color, radarHpValueForeground);
            expect(hpSpan.style!.fontWeight, FontWeight.w700);
          } else {
            expect(hpSpan.style, isNull);
          }
          final description =
              tester.widgetList<Tooltip>(find.byType(Tooltip)).first.message!;
          expect(description, contains(l10n.healthNotice));
          expect(description, contains('${hp ?? '—'} / ${maximum ?? '—'}'));
          expect(description, isNot(contains('26811 / 24991')));
          if (percent != null) {
            expect(description, contains(l10n.healthPercentageNotice));
          }
          if (hp == null) {
            expect(description, contains(l10n.healthCurrentUnknown));
          } else if (maximum == null || maximum == '0') {
            expect(description, contains(l10n.healthMaximumUnavailable));
          } else if (health.exceedsMaximum) {
            expect(description, contains(l10n.healthInconsistent));
          }
          expect(tester.takeException(), isNull);
        }
      },
    );

    testWidgets('health without an appearance keeps a compact row in $locale', (
      tester,
    ) async {
      await tester.pumpWidget(
        harness(
          PlayerRow(
            contact: contact(
              RadarClass.gladiator,
              health: RadarHealth.fromJson({
                'hp': '12345',
                'hpMax': null,
                'hpPercent': null,
              }),
            ),
          ),
          width: 296,
          locale: locale,
        ),
      );
      await tester.pumpAndSettle();
      final l10n = AppLocalizations.of(tester.element(find.byType(PlayerRow)));
      expect(find.text(l10n.appearanceHp('12345')), findsOneWidget);
      expect(tester.getSize(find.byType(PlayerRow)).height, closeTo(28, 0.01));
      expect(find.byKey(const ValueKey('appearance-cp-value')), findsNothing);
      final description =
          tester.widgetList<Tooltip>(find.byType(Tooltip)).first.message!;
      expect(description, contains(l10n.healthNotice));
      expect(description, isNot(contains(l10n.appearanceNotice)));
      expect(tester.takeException(), isNull);
    });

    testWidgets(
      'activity overrides appearance without reviving unknowns in $locale',
      (tester) async {
        const appearance = RadarAppearance(
          buffCount: 18,
          movementCode: 8,
          inCombat: true,
        );
        double? originalHeight;
        for (final (flying, combat) in <(bool?, bool?)>[
          (true, false),
          (false, true),
          (null, false),
          (null, null),
        ]) {
          await tester.pumpWidget(
            harness(
              PlayerRow(
                contact: contact(
                  RadarClass.gladiator,
                  appearance: appearance,
                  activity: (inCombat: combat, isFlying: flying),
                ),
              ),
              width: 326,
              locale: locale,
            ),
          );
          await tester.pumpAndSettle();
          originalHeight ??= tester.getSize(find.byType(PlayerRow)).height;
          expect(tester.getSize(find.byType(PlayerRow)).height, originalHeight);
          expect(
            find.byKey(const ValueKey('appearance-flight')),
            flying == true ? findsOneWidget : findsNothing,
          );
          expect(
            find.byKey(const ValueKey('appearance-combat')),
            combat == null ? findsNothing : findsOneWidget,
          );
          final context = tester.element(find.byType(PlayerRow));
          final l10n = AppLocalizations.of(context);
          final flightLabel = switch (flying) {
            true => l10n.activityFlying,
            false => l10n.activityNotFlying,
            null => l10n.activityFlightUnknown,
          };
          final combatLabel = switch (combat) {
            true => l10n.activityInCombat,
            false => l10n.activityOutOfCombat,
            null => l10n.activityCombatUnknown,
          };
          final description =
              tester
                  .widget<Tooltip>(
                    find
                        .descendant(
                          of: find.byType(PlayerRow),
                          matching: find.byType(Tooltip),
                        )
                        .first,
                  )
                  .message!;
          expect(description, contains(flightLabel));
          expect(description, contains(combatLabel));
          expect(description, contains(l10n.appearanceBuffsNotice));
          expect(find.text('18 buffs'), findsOneWidget);
          expect(find.text(l10n.appearanceAt), findsOneWidget);
          if (flying == true) {
            expect(find.byTooltip(flightLabel), findsOneWidget);
            final icon = tester.widget<Icon>(
              find.byKey(const ValueKey('appearance-flight')),
            );
            expect(icon.icon, Icons.flight);
            expect(icon.color, const Color(0xff34f1ee));
          }
          if (combat != null) {
            expect(find.byTooltip(combatLabel), findsOneWidget);
            final icon = tester.widget<Icon>(
              find.byKey(const ValueKey('appearance-combat')),
            );
            expect(
              icon.icon,
              combat ? Icons.sports_martial_arts : Icons.shield_outlined,
            );
            expect(
              icon.color,
              combat ? const Color(0xffff5252) : radarPlayerForeground,
            );
          }
          expect(tester.takeException(), isNull);
        }
      },
    );

    testWidgets(
      'activity-only legacy contact retains its one-line height in $locale',
      (tester) async {
        await tester.pumpWidget(
          harness(
            PlayerRow(contact: contact(RadarClass.gladiator)),
            locale: locale,
          ),
        );
        await tester.pumpAndSettle();
        final originalHeight = tester.getSize(find.byType(PlayerRow)).height;
        await tester.pumpWidget(
          harness(
            PlayerRow(
              contact: contact(
                RadarClass.gladiator,
                activity: (inCombat: true, isFlying: true),
              ),
            ),
            locale: locale,
          ),
        );
        await tester.pumpAndSettle();
        final l10n = AppLocalizations.of(
          tester.element(find.byType(PlayerRow)),
        );
        expect(tester.getSize(find.byType(PlayerRow)).height, originalHeight);
        expect(find.byTooltip(l10n.activityFlying), findsOneWidget);
        expect(find.byTooltip(l10n.activityInCombat), findsOneWidget);
        final description =
            tester
                .widget<Tooltip>(
                  find
                      .descendant(
                        of: find.byType(PlayerRow),
                        matching: find.byType(Tooltip),
                      )
                      .first,
                )
                .message!;
        expect(description, contains(l10n.activityFlying));
        expect(description, contains(l10n.activityInCombat));
        expect(description, isNot(contains(l10n.appearanceNotice)));
        expect(tester.takeException(), isNull);
      },
    );

    testWidgets('only confirmed appearance states get icons in $locale', (
      tester,
    ) async {
      double? originalHeight;
      for (final (movement, combat) in <(int?, bool?)>[
        (null, null),
        (7, true),
        (8, false),
        (1, null),
        (6, null),
        (255, null),
      ]) {
        await tester.pumpWidget(
          harness(
            PlayerRow(
              contact: contact(
                RadarClass.gladiator,
                appearance: RadarAppearance(
                  buffCount: 18,
                  movementCode: movement,
                  inCombat: combat,
                ),
              ),
            ),
            width: 326,
            locale: locale,
          ),
        );
        await tester.pumpAndSettle();
        originalHeight ??= tester.getSize(find.byType(PlayerRow)).height;
        expect(tester.getSize(find.byType(PlayerRow)).height, originalHeight);
        final flying = movement == 7 || movement == 8;
        expect(
          find.byKey(const ValueKey('appearance-flight')),
          flying ? findsOneWidget : findsNothing,
        );
        expect(
          find.byKey(const ValueKey('appearance-combat')),
          combat != null ? findsOneWidget : findsNothing,
        );
        if (flying) {
          expect(
            find.byTooltip(
              locale == 'fr' ? 'En vol à l’apparition' : 'Flying at appearance',
            ),
            findsOneWidget,
          );
        }
        if (combat != null) {
          expect(
            tester
                .widget<Icon>(find.byKey(const ValueKey('appearance-combat')))
                .icon,
            combat ? Icons.sports_martial_arts : Icons.shield_outlined,
          );
        }
        final description =
            tester.widget<Tooltip>(find.byType(Tooltip).first).message!;
        if (!flying) {
          expect(
            description,
            contains(
              locale == 'fr' ? 'Vol non confirmé' : 'Flight not confirmed',
            ),
          );
        }
        if (combat == null) {
          expect(
            description,
            contains(
              locale == 'fr'
                  ? 'État de combat inconnu'
                  : 'Unknown combat state',
            ),
          );
        }
        expect(
          find.text(locale == 'fr' ? 'à l’apparition' : 'at appearance'),
          findsOneWidget,
        );
        expect(tester.takeException(), isNull);
      }
    });

    testWidgets('renders appearance details and snapshot meaning in $locale', (
      tester,
    ) async {
      final semantics = tester.ensureSemantics();
      try {
        await tester.pumpWidget(
          harness(
            PlayerRow(
              contact: contact(
                RadarClass.elementalist,
                name: 'Nane',
                appearance: details,
              ),
            ),
            width: 326,
            locale: locale,
          ),
        );
        await tester.pumpAndSettle();
        expect(find.text('20 buffs'), findsOneWidget);
        final compactCp = locale == 'fr' ? '122,4 K' : '122.4 K';
        expect(find.text(compactCp), findsOneWidget);
        expect(find.text('3428'), findsOneWidget);
        expect(find.text('CP'), findsNothing);
        expect(find.text('GS'), findsNothing);
        for (final stat in ['cp', 'gs']) {
          final imageFinder = find.image(
            AssetImage('assets/icons/stats/$stat.png'),
          );
          expect(imageFinder, findsOneWidget);
          final image = tester.widget<Image>(imageFinder);
          expect(image.color, stat == 'gs' ? const Color(0xffeeeeee) : null);
          expect(image.colorBlendMode, stat == 'gs' ? BlendMode.srcIn : null);
          expect(image.fit, BoxFit.contain);
          expect(tester.getSize(imageFinder), const Size(14, 14));
          expect(find.byTooltip(stat.toUpperCase()), findsOneWidget);
        }
        expect(
          find.text(locale == 'fr' ? 'PV 107,3 %' : 'HP 107.3 %'),
          findsOneWidget,
        );
        expect(
          find.text(locale == 'fr' ? 'à l’apparition' : 'at appearance'),
          findsOneWidget,
        );
        expect(
          find.image(const AssetImage('assets/icons/ranks/grade_03.webp')),
          findsOneWidget,
        );
        expect(
          find.byTooltip(locale == 'fr' ? 'Général en chef' : 'Marshal'),
          findsOneWidget,
        );
        final nameRect = tester.getRect(find.text('Nane'));
        final hpRect = tester.getRect(
          find.text(locale == 'fr' ? 'PV 107,3 %' : 'HP 107.3 %'),
        );
        final buffsRect = tester.getRect(find.text('20 buffs'));
        final cpRect = tester.getRect(find.text(compactCp));
        final gsRect = tester.getRect(find.text('3428'));
        final rankRect = tester.getRect(
          find.image(const AssetImage('assets/icons/ranks/grade_03.webp')),
        );
        final classFinder = find.image(
          const AssetImage('assets/icons/classes/elementalist.png'),
        );
        final classRect = tester.getRect(classFinder);
        final rowRect = tester.getRect(find.byType(PlayerRow));
        expect(classRect.left, rowRect.left);
        expect(classRect.top, rowRect.top);
        expect(classRect.bottom, rowRect.bottom);
        expect(classRect.width, rankRect.width);
        expect(tester.widget<Image>(classFinder).color, isNull);
        expect(nameRect.left, greaterThanOrEqualTo(classRect.right + 6));
        expect(hpRect.left - nameRect.right, closeTo(4, 0.01));
        final hpText = tester.widget<Text>(
          find.text(locale == 'fr' ? 'PV 107,3 %' : 'HP 107.3 %'),
        );
        final hpSpan = hpText.textSpan! as TextSpan;
        expect(hpSpan.style!.color, const Color(0xffff5252));
        expect(hpSpan.style!.fontWeight, FontWeight.w700);
        for (final span in hpSpan.children!.cast<TextSpan>()) {
          expect(span.style, isNull); // Whole label uses the parent style.
        }
        final cpText = tester.widget<Text>(find.text(compactCp));
        expect(cpText.style!.color, const Color(0xff34f1ee));
        expect(cpText.style!.fontWeight, FontWeight.w700);
        final gsText = tester.widget<Text>(find.text('3428'));
        expect(gsText.style!.fontWeight, FontWeight.w700);
        expect(gsText.style!.color, Colors.white);
        expect(buffsRect.top, greaterThanOrEqualTo(nameRect.bottom));
        expect(cpRect.bottom, lessThanOrEqualTo(gsRect.top));
        expect(cpRect.right, lessThanOrEqualTo(rankRect.left));
        expect(gsRect.right, lessThanOrEqualTo(rankRect.left));
        final tooltips = tester.widgetList<Tooltip>(find.byType(Tooltip));
        final description = tooltips.first.message!;
        expect(description, contains('CP 122397'));
        expect(description, contains('26811 / 24991'));
        expect(description, contains('Guilde témoin'));
        expect(description, contains('12.5'));
        expect(description, contains(locale == 'fr' ? 'dépassent' : 'exceeds'));
        expect(find.bySemanticsLabel(description), findsOneWidget);
        expect(
          tester.getSize(find.byType(PlayerRow)).height,
          lessThanOrEqualTo(60),
        );
        expect(tester.takeException(), isNull);
      } finally {
        semantics.dispose();
      }
    });
  }

  testWidgets(
    'unknown snapshot does not invent a rank, numeric value or zero buffs',
    (tester) async {
      await tester.pumpWidget(
        harness(
          PlayerRow(
            contact: contact(
              RadarClass.unknown,
              appearance: const RadarAppearance(pvpRankCode: 99),
            ),
          ),
          width: 326,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('— buffs'), findsOneWidget);
      expect(find.text('—'), findsNWidgets(2));
      final gsText = tester.widget<Text>(
        find.byKey(const ValueKey('appearance-gs-value')),
      );
      expect(gsText.style!.fontWeight, isNot(FontWeight.w700));
      expect(find.text('PV —'), findsOneWidget);
      expect(find.byType(Image), findsNWidgets(2));
      expect(find.text('0 buffs'), findsNothing);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets('a complete empty effects list displays zero buffs', (
    tester,
  ) async {
    await tester.pumpWidget(
      harness(
        PlayerRow(
          contact: contact(
            RadarClass.cleric,
            appearance: const RadarAppearance(buffCount: 0),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('0 buffs'), findsOneWidget);
    expect(find.text('— buffs'), findsNothing);
  });

  testWidgets(
    'all nineteen approved ranks use their exact local image and tooltip',
    (tester) async {
      for (var rank = 1; rank <= 19; rank++) {
        await tester.pumpWidget(
          harness(
            PlayerRow(
              contact: contact(
                RadarClass.gladiator,
                appearance: RadarAppearance(pvpRankCode: rank),
              ),
            ),
            width: 326,
          ),
        );
        await tester.pumpAndSettle();
        final asset =
            'assets/icons/ranks/grade_${rank.toString().padLeft(2, '0')}.webp';
        expect(find.image(AssetImage(asset)), findsOneWidget);
        final image = tester.widget<Image>(find.image(AssetImage(asset)));
        expect(image.color, isNull);
        expect(image.filterQuality, FilterQuality.high);
        final rankRect = tester.getRect(find.image(AssetImage(asset)));
        final rowRect = tester.getRect(find.byType(PlayerRow));
        expect(rankRect.right, rowRect.right);
        expect(rankRect.top, rowRect.top);
        expect(rankRect.bottom, rowRect.bottom);
        expect(rankRect.width, 40);
        final l10n = AppLocalizations.of(
          tester.element(find.byType(PlayerRow)),
        );
        expect(
          find.byTooltip(l10n.appearanceRankName('g$rank')),
          findsOneWidget,
        );
        expect(tester.takeException(), isNull);
      }
    },
  );

  testWidgets(
    'large exact values and long names fit minimum width at double text scale',
    (tester) async {
      await tester.pumpWidget(
        harness(
          PlayerRow(
            contact: contact(
              RadarClass.elementalist,
              name: 'Петоводка — 玩家名稱 — Nom vraiment très long',
              appearance: const RadarAppearance(
                hp: '9223372036854775807',
                hpMax: '9223372036854775807',
                hpPercent: 100,
                cp: 0x7fffffffffffffff,
                gs: 0x7fffffff,
                pvpRankCode: 1,
                buffCount: 128,
                inCombat: true,
                movementCode: 8,
              ),
            ),
          ),
          width: 296,
          scale: 2,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('128 buffs'), findsOneWidget);
      expect(find.text('9223372036854775,8 K'), findsOneWidget);
      expect(tester.getSize(find.byType(PlayerRow)).height, greaterThan(40));
      expect(tester.takeException(), isNull);
    },
  );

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
          expect(tester.getSize(find.byType(Image)), const Size(40, 28));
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
