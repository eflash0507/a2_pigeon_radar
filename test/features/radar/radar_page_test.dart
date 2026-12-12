import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:a2_ef_radar/app/app.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:a2_ef_radar/features/radar/data/radar_repository.dart';
import 'package:a2_ef_radar/features/radar/presentation/controllers/radar_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_repository_test.dart' show TestRadarSource, testPlayer;
import 'radar_contact_test.dart' show appearanceFields;

void main() {
  group('RadarPage', () {
    testWidgets(
      'activity updates preserve presence, row order and appearance',
      (tester) async {
        tester.view.physicalSize = const Size(350, 600);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.resetPhysicalSize);
        addTearDown(tester.view.resetDevicePixelRatio);
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [
              radarRepositoryProvider.overrideWithValue(repository),
              declaredOwnFactionProvider.overrideWithValue(2),
            ],
            child: const RadarApp(locale: Locale('fr')),
          ),
        );
        await tester.pumpAndSettle();
        await repository.start();
        final older = testPlayer(
          key: 'ely:older',
          name: 'Ély ancien',
          lastAppearanceSequence: 7,
        );
        final latest = <String, Object?>{
          ...testPlayer(
            key: 'ely:latest',
            name: 'Ély récent',
            lastAppearanceSequence: 8,
          ),
          'appearance': {
            ...appearanceFields(),
            'inCombat': true,
            'movementCode': 8,
          },
        };
        final commandsBeforeUpdates = [...source.commands];
        Element? element;
        double? originalHeight;
        var revision = 0;
        for (final (flying, combat) in <(bool?, bool?)>[
          (true, false),
          (false, true),
          (null, false),
          (null, null),
        ]) {
          source.snapshot(++revision, [
            older,
            {
              ...latest,
              'activity': {'inCombat': combat, 'isFlying': flying},
            },
          ]);
          await tester.pumpAndSettle();
          final row = find.byKey(const ValueKey('ely:latest'));
          element ??= tester.element(row);
          originalHeight ??= tester.getSize(row).height;
          expect(tester.element(row), same(element));
          expect(tester.getSize(row).height, originalHeight);
          expect(
            tester
                .widgetList<PlayerRow>(find.byType(PlayerRow))
                .map((row) => row.contact.key),
            ['ely:latest', 'ely:older'],
          );
          expect(find.text('2 joueurs affichés'), findsOneWidget);
          expect(
            tester
                .widget<Text>(
                  find.byKey(const ValueKey('faction-count-opposing')),
                )
                .data,
            '2/10',
          );
          expect(
            tester
                .widget<Text>(find.byKey(const ValueKey('faction-count-own')))
                .data,
            '0/10',
          );
          expect(
            find.descendant(
              of: row,
              matching: find.byKey(const ValueKey('appearance-flight')),
            ),
            flying == true ? findsOneWidget : findsNothing,
          );
          final combatIcon = find.descendant(
            of: row,
            matching: find.byKey(const ValueKey('appearance-combat')),
          );
          expect(combatIcon, combat == null ? findsNothing : findsOneWidget);
          if (combat != null) {
            expect(
              tester.widget<Icon>(combatIcon).icon,
              combat ? Icons.sports_martial_arts : Icons.shield_outlined,
            );
          }
          final contact = tester.widget<PlayerRow>(row).contact;
          expect(contact.lastAppearanceSequence, 8);
          expect(contact.activity, (inCombat: combat, isFlying: flying));
          expect(contact.appearance!.inCombat, isTrue);
          expect(contact.appearance!.movementCode, 8);
          expect(contact.appearance!.buffCount, 20);
          expect(contact.appearance!.cp, 235422);
          expect(contact.appearance!.gs, 3428);
          expect(repository.current.players.length, 2);
          expect(source.commands, commandsBeforeUpdates);
          expect(tester.takeException(), isNull);
        }
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    for (final locale in ['fr', 'en']) {
      testWidgets(
        'health updates preserve row identity, ordering, counts and activity in $locale',
        (tester) async {
          tester.view.physicalSize = const Size(350, 600);
          tester.view.devicePixelRatio = 1;
          addTearDown(tester.view.resetPhysicalSize);
          addTearDown(tester.view.resetDevicePixelRatio);
          final source = TestRadarSource();
          final repository = RadarRepository(source);
          await tester.pumpWidget(
            ProviderScope(
              overrides: [
                radarRepositoryProvider.overrideWithValue(repository),
                declaredOwnFactionProvider.overrideWithValue(2),
              ],
              child: RadarApp(locale: Locale(locale)),
            ),
          );
          await tester.pumpAndSettle();
          await repository.start();
          final older = testPlayer(
            key: 'ely:older',
            name: 'Ély ancien',
            lastAppearanceSequence: 7,
          );
          final ally = testPlayer(
            key: 'asmo:ally',
            name: 'Asmo',
            faction: 2,
            lastAppearanceSequence: 6,
          );
          final latest = <String, Object?>{
            ...testPlayer(
              key: 'ely:latest',
              name: 'Ély récent',
              lastAppearanceSequence: 8,
            ),
            'appearance': {
              ...appearanceFields(),
              'inCombat': true,
              'movementCode': 8,
            },
            'activity': {'inCombat': true, 'isFlying': true},
          };
          var revision = 0;
          source.snapshot(++revision, [older, ally, latest]);
          await tester.pumpAndSettle();
          final row = find.byKey(const ValueKey('ely:latest'));
          final element = tester.element(row);
          final originalHeight = tester.getSize(row).height;
          final commands = [...source.commands];
          expect(tester.widget<PlayerRow>(row).contact.health, isNull);
          for (final (hp, maximum, percent, display)
              in <(String?, String?, num?, String)>[
                ('250', '1000', 25, '25 %'),
                ('0', '1000', 0, '0 %'),
                ('16764', null, null, '16764'),
                ('1001', '1000', null, '1001'),
                (null, null, null, '—'),
              ]) {
            source.snapshot(++revision, [
              older,
              ally,
              {
                ...latest,
                'health': {'hp': hp, 'hpMax': maximum, 'hpPercent': percent},
              },
            ]);
            await tester.pump();
            await tester.pump(const Duration(milliseconds: 100));
            expect(tester.element(row), same(element));
            expect(tester.getSize(row).height, originalHeight);
            expect(
              tester
                  .widgetList<PlayerRow>(find.byType(PlayerRow))
                  .map((item) => item.contact.key),
              ['ely:latest', 'ely:older', 'asmo:ally'],
            );
            expect(
              find.descendant(
                of: row,
                matching: find.text('${locale == 'fr' ? 'PV' : 'HP'} $display'),
              ),
              findsOneWidget,
            );
            expect(
              find.text(
                locale == 'fr' ? '3 joueurs affichés' : '3 players displayed',
              ),
              findsOneWidget,
            );
            expect(
              tester
                  .widget<Text>(
                    find.byKey(const ValueKey('faction-count-opposing')),
                  )
                  .data,
              '2/10',
            );
            expect(
              tester
                  .widget<Text>(find.byKey(const ValueKey('faction-count-own')))
                  .data,
              '1/10',
            );
            final contact = tester.widget<PlayerRow>(row).contact;
            expect(contact.lastAppearanceSequence, 8);
            expect(contact.name, 'Ély récent');
            expect(contact.factionCode, 1);
            expect(contact.health!.hp, hp);
            expect(contact.health!.hpMax, maximum);
            expect(contact.health!.hpPercent, percent);
            expect(contact.activity, (inCombat: true, isFlying: true));
            expect(contact.appearance!.hp, '26811');
            expect(contact.appearance!.hpMax, '24991');
            expect(contact.appearance!.buffCount, 20);
            expect(contact.appearance!.cp, 235422);
            expect(contact.appearance!.gs, 3428);
            expect(
              find.descendant(of: row, matching: find.byIcon(Icons.flight)),
              findsOneWidget,
            );
            expect(
              find.descendant(
                of: row,
                matching: find.byIcon(Icons.sports_martial_arts),
              ),
              findsOneWidget,
            );
            // Health does not replay the activation pulse of an unchanged state.
            for (final scale in tester.widgetList<ScaleTransition>(
              find.descendant(of: row, matching: find.byType(ScaleTransition)),
            )) {
              expect(scale.scale.value, 1);
            }
            expect(repository.current.players.length, 3);
            expect(repository.current.elySoundEnabled, isTrue);
            expect(repository.current.asmoSoundEnabled, isTrue);
            expect(source.commands, commands);
            expect(tester.takeException(), isNull);
          }
          // A new appearance replaces its health context; stale received values vanish.
          source.snapshot(++revision, [
            older,
            ally,
            {...latest, 'lastAppearanceSequence': 9},
          ]);
          await tester.pumpAndSettle();
          expect(tester.widget<PlayerRow>(row).contact.health, isNull);
          expect(
            find.descendant(
              of: row,
              matching: find.text(locale == 'fr' ? 'PV 107,3 %' : 'HP 107.3 %'),
            ),
            findsOneWidget,
          );
          await tester.pumpWidget(const SizedBox.shrink());
          await tester.runAsync(repository.shutdown);
        },
      );

      for (final ownFaction in [1, 2]) {
        testWidgets(
          'should control faction sounds independently in $locale with own faction $ownFaction',
          (tester) async {
            tester.view.physicalSize = const Size(390, 600);
            tester.view.devicePixelRatio = 1;
            addTearDown(tester.view.resetPhysicalSize);
            addTearDown(tester.view.resetDevicePixelRatio);
            final semantics = tester.ensureSemantics();
            try {
              final source = TestRadarSource();
              final repository = RadarRepository(source);
              await tester.pumpWidget(
                ProviderScope(
                  overrides: [
                    radarRepositoryProvider.overrideWithValue(repository),
                    declaredOwnFactionProvider.overrideWithValue(ownFaction),
                  ],
                  child: RadarApp(locale: Locale(locale)),
                ),
              );
              await tester.pumpAndSettle();
              final ely = find.byKey(const ValueKey('faction-sound-1'));
              final asmo = find.byKey(const ValueKey('faction-sound-2'));
              for (final code in [1, 2]) {
                final button = find.byKey(ValueKey('faction-sound-$code'));
                final group = code == ownFaction ? 'own' : 'opposing';
                final count = find.byKey(ValueKey('faction-count-$group'));
                final marker = find.byKey(ValueKey('faction-title-$group'));
                expect(tester.getSize(button), const Size.square(28));
                expect(tester.getSize(marker), const Size.square(28));
                expect(
                  tester.getTopLeft(button).dy,
                  tester.getTopLeft(marker).dy,
                );
                expect(
                  tester.getTopRight(button).dx,
                  tester.getTopLeft(count).dx,
                );
                final icon = tester.widget<Icon>(
                  find.descendant(of: button, matching: find.byType(Icon)),
                );
                expect(icon.icon, Icons.volume_up);
                expect(icon.size, 20);
              }
              final elySemantics = find.byKey(
                const ValueKey('faction-sound-semantics-1'),
              );
              expect(
                tester.getSemantics(elySemantics),
                matchesSemantics(
                  label: locale == 'fr' ? 'Son Ely' : 'Ely sound',
                  value: locale == 'fr' ? 'Activé' : 'Enabled',
                  isButton: true,
                  hasEnabledState: true,
                  isEnabled: true,
                  hasToggledState: true,
                  isToggled: true,
                  hasTapAction: true,
                ),
              );
              expect(
                find.byTooltip(
                  locale == 'fr' ? 'Couper le son Ely' : 'Mute Ely sound',
                ),
                findsOneWidget,
              );
              await tester.tap(ely);
              await tester.pumpAndSettle();
              expect(repository.current.elySoundEnabled, isFalse);
              expect(repository.current.asmoSoundEnabled, isTrue);
              expect(source.commands.last, {
                'command': 'sound_settings',
                'elyEnabled': false,
                'asmoEnabled': true,
              });
              expect(
                find.byTooltip(
                  locale == 'fr' ? 'Activer le son Ely' : 'Enable Ely sound',
                ),
                findsOneWidget,
              );
              expect(
                tester.getSemantics(elySemantics).value,
                locale == 'fr' ? 'Désactivé' : 'Disabled',
              );
              expect(
                tester
                    .widget<Icon>(
                      find.descendant(of: ely, matching: find.byType(Icon)),
                    )
                    .icon,
                Icons.volume_off,
              );
              await tester.tap(asmo);
              await tester.pumpAndSettle();
              expect(repository.current.elySoundEnabled, isFalse);
              expect(repository.current.asmoSoundEnabled, isFalse);
              await tester.tap(ely);
              await tester.pumpAndSettle();
              expect(repository.current.elySoundEnabled, isTrue);
              expect(repository.current.asmoSoundEnabled, isFalse);
              expect(tester.takeException(), isNull);
              await tester.pumpWidget(const SizedBox.shrink());
              await tester.runAsync(repository.shutdown);
            } finally {
              semantics.dispose();
            }
          },
        );
      }
    }

    testWidgets(
      'should wait for sound acknowledgement without changing contacts',
      (tester) async {
        final source = TestRadarSource()..acknowledgeSoundSettings = false;
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(locale: Locale('fr')),
          ),
        );
        await tester.pumpAndSettle();
        for (final code in [1, 2]) {
          expect(
            tester
                .widget<IconButton>(find.byKey(ValueKey('faction-sound-$code')))
                .onPressed,
            isNull,
          );
        }
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': true,
          'asmoEnabled': true,
        });
        await tester.pumpAndSettle();
        source.acknowledgeSoundSettings = true;
        await repository.start();
        source.snapshot(1, [testPlayer()]);
        await tester.pumpAndSettle();
        source.acknowledgeSoundSettings = false;
        final ely = find.byKey(const ValueKey('faction-sound-1'));
        final asmo = find.byKey(const ValueKey('faction-sound-2'));
        final commandsBefore = source.commands.length;
        await tester.tap(ely);
        await tester.pump();
        expect(repository.current.soundSettingsPending, isTrue);
        expect(repository.current.elySoundEnabled, isTrue);
        expect(tester.widget<IconButton>(ely).onPressed, isNull);
        expect(tester.widget<IconButton>(asmo).onPressed, isNull);
        expect(find.byTooltip('Couper le son Ely'), findsOneWidget);
        await tester.tap(asmo);
        await tester.pump();
        expect(source.commands.length, commandsBefore + 1);
        expect(find.text('Петоводка'), findsOneWidget);
        source.emit({
          'type': 'sound_settings',
          'elyEnabled': false,
          'asmoEnabled': true,
        });
        await tester.pumpAndSettle();
        expect(repository.current.soundSettingsPending, isFalse);
        expect(repository.current.elySoundEnabled, isFalse);
        expect(tester.widget<IconButton>(ely).onPressed, isNotNull);
        expect(tester.widget<IconButton>(asmo).onPressed, isNotNull);
        expect(find.text('Петоводка'), findsOneWidget);
        expect(find.text('1 joueur affiché'), findsOneWidget);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    for (final locale in ['fr', 'en']) {
      testWidgets(
        'should update tracked totals and threshold colors without adding rows in $locale',
        (tester) async {
          tester.view.physicalSize = const Size(350, 1200);
          tester.view.devicePixelRatio = 1;
          addTearDown(tester.view.resetPhysicalSize);
          addTearDown(tester.view.resetDevicePixelRatio);
          final source = TestRadarSource();
          final repository = RadarRepository(source);
          await tester.pumpWidget(
            ProviderScope(
              overrides: [
                radarRepositoryProvider.overrideWithValue(repository),
              ],
              child: RadarApp(locale: Locale(locale)),
            ),
          );
          await tester.pumpAndSettle();
          final initialColor =
              tester
                  .widget<Text>(
                    find.byKey(const ValueKey('faction-count-opposing')),
                  )
                  .style
                  ?.color;
          await repository.start();
          var revision = 0;
          for (final (elyTotal, asmoTotal) in [
            (0, 0),
            (10, 11),
            (30, 31),
            (31, 30),
            (11, 10),
            (0, 0),
          ]) {
            source.snapshot(++revision, [
              for (var code = 1; code <= 2; code++)
                for (var i = 1; i <= (code == 1 ? elyTotal : asmoTotal); i++)
                  testPlayer(
                    key: 'faction:$code:$i',
                    faction: code,
                    lastAppearanceSequence: code * 100 + i,
                  ),
              testPlayer(key: 'unknown', faction: null),
              testPlayer(key: 'unsupported', faction: 7),
            ]);
            await tester.pumpAndSettle();
            var displayedCount = 0;
            for (final (id, total) in [
              ('opposing', elyTotal),
              ('own', asmoTotal),
            ]) {
              final displayed = total < 10 ? total : 10;
              displayedCount += displayed;
              final count = tester.widget<Text>(
                find.byKey(ValueKey('faction-count-$id')),
              );
              expect(count.data, '$displayed/${total > 10 ? total : 10}');
              expect(
                count.style?.color,
                total > 30
                    ? const Color(0xffff5252)
                    : total > 10
                    ? const Color(0xff69f0ae)
                    : initialColor,
              );
              final description =
                  locale == 'fr'
                      ? '$displayed affichés · $total suivis. Jusqu’à 10 lignes par faction.'
                      : '$displayed displayed · $total tracked. Up to 10 rows per faction.';
              expect(count.semanticsLabel, description);
              expect(find.byTooltip(description), findsAtLeastNWidgets(1));
            }
            expect(find.byType(PlayerRow), findsNWidgets(displayedCount));
            expect(find.byKey(const ValueKey('player-count')), findsOneWidget);
            expect(tester.takeException(), isNull);
            if (revision == 3) {
              await tester.tap(find.byKey(const ValueKey('faction-sound-1')));
              await tester.pumpAndSettle();
              expect(repository.current.elySoundEnabled, isFalse);
              expect(find.text('10/30'), findsOneWidget);
              expect(find.text('10/31'), findsOneWidget);
            }
          }
          expect(repository.current.elySoundEnabled, isFalse);
          expect(repository.current.asmoSoundEnabled, isTrue);
          await repository.stop();
          await tester.pumpAndSettle();
          expect(find.text('0/10'), findsNWidgets(2));
          await tester.pumpWidget(const SizedBox.shrink());
          await tester.runAsync(repository.shutdown);
        },
      );

      testWidgets(
        'should show two localized groups and twenty ordered rows in $locale',
        (tester) async {
          tester.view.physicalSize = const Size(680, 2400);
          tester.view.devicePixelRatio = 1;
          addTearDown(tester.view.resetPhysicalSize);
          addTearDown(tester.view.resetDevicePixelRatio);
          final source = TestRadarSource();
          final repository = RadarRepository(source);
          await tester.pumpWidget(
            ProviderScope(
              overrides: [
                radarRepositoryProvider.overrideWithValue(repository),
              ],
              child: RadarApp(locale: Locale(locale)),
            ),
          );
          await tester.pumpAndSettle();
          expect(find.text('A2 pigeon radar'), findsOneWidget);
          expect(
            find.image(const AssetImage('assets/branding/logo.png')),
            findsOneWidget,
          );
          expect(find.byTooltip('Ely'), findsOneWidget);
          expect(find.byTooltip('Asmo'), findsOneWidget);
          expect(find.text('0/10'), findsNWidgets(2));
          await tester.tap(find.byKey(const ValueKey('capture-toggle')));
          await tester.pumpAndSettle();
          source.snapshot(1, [
            for (var i = 1; i <= 12; i++)
              testPlayer(
                key: 'elyos:$i',
                name: 'Ély $i',
                faction: 1,
                lastAppearanceSequence: i,
              ),
            for (var i = 1; i <= 12; i++)
              testPlayer(
                key: 'asmodian:$i',
                name: 'Асмо $i',
                faction: 2,
                lastAppearanceSequence: 100 + i,
              ),
            testPlayer(
              key: 'unknown',
              name: 'Unclassified',
              faction: null,
              lastAppearanceSequence: 999,
            ),
          ]);
          await tester.pumpAndSettle();
          expect(
            find.text(
              locale == 'fr' ? '20 joueurs affichés' : '20 players displayed',
            ),
            findsOneWidget,
          );
          expect(find.text('10/12'), findsNWidgets(2));
          expect(find.byType(PlayerRow), findsNWidgets(20));
          expect(find.text('Ély 1'), findsNothing);
          expect(find.text('Асмо 2'), findsNothing);
          expect(find.text('Unclassified'), findsNothing);
          final rows =
              tester.widgetList<PlayerRow>(find.byType(PlayerRow)).toList();
          expect(rows.map((row) => row.contact.key), [
            for (var i = 12; i >= 3; i--) 'elyos:$i',
            for (var i = 12; i >= 3; i--) 'asmodian:$i',
          ]);
          expect(tester.takeException(), isNull);
          await tester.pumpWidget(const SizedBox.shrink());
          await tester.runAsync(repository.shutdown);
        },
      );
    }

    testWidgets(
      'should preserve scroll and stable row elements when a contact moves to the front',
      (tester) async {
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(locale: Locale('fr')),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.byKey(const ValueKey('capture-toggle')));
        await tester.pumpAndSettle();
        final players = [
          for (var i = 1; i <= 12; i++)
            testPlayer(
              key: 'elyos:$i',
              name: 'Ély $i',
              lastAppearanceSequence: i,
            ),
          for (var i = 1; i <= 12; i++)
            testPlayer(
              key: 'asmodian:$i',
              name: 'Asmo $i',
              faction: 2,
              lastAppearanceSequence: 100 + i,
            ),
        ];
        source.snapshot(1, players);
        await tester.pumpAndSettle();
        await tester.drag(find.byType(CustomScrollView), const Offset(0, -120));
        await tester.pumpAndSettle();
        final scrollable = tester.state<ScrollableState>(
          find.byType(Scrollable),
        );
        final offset = scrollable.position.pixels;
        expect(offset, greaterThan(0));
        final stableRow = find.byKey(const ValueKey('elyos:8'));
        expect(stableRow, findsOneWidget);
        final element = tester.element(stableRow);
        source.snapshot(2, [
          for (final player in players)
            if (player['key'] == 'elyos:1')
              {...player, 'lastAppearanceSequence': 200}
            else
              player,
        ]);
        await tester.pumpAndSettle();
        expect(scrollable.position.pixels, offset);
        expect(tester.element(stableRow), same(element));
        await tester.drag(find.byType(CustomScrollView), const Offset(0, 1000));
        await tester.pumpAndSettle();
        expect(find.byKey(const ValueKey('elyos:1')), findsOneWidget);
        expect(find.byKey(const ValueKey('elyos:3')), findsNothing);
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets('should show zero, receive UTF8 players and clear on stop', (
      tester,
    ) async {
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [radarRepositoryProvider.overrideWithValue(repository)],
          child: const RadarApp(locale: Locale('fr')),
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('0 joueur affiché'), findsOneWidget);
      expect(find.text('Aucun joueur affiché'), findsNWidgets(2));
      await tester.tap(find.byKey(const ValueKey('capture-toggle')));
      await tester.pumpAndSettle();
      source.snapshot(1, [testPlayer()]);
      await tester.pump();
      expect(find.text('Петоводка'), findsOneWidget);
      expect(find.text('Spiritualiste'), findsNothing);
      expect(find.byTooltip('Петоводка — Spiritualiste'), findsOneWidget);
      expect(
        find.image(const AssetImage('assets/icons/classes/elementalist.png')),
        findsOneWidget,
      );
      expect(find.text('1 joueur affiché'), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('capture-toggle')));
      await tester.pumpAndSettle();
      expect(find.text('Петоводка'), findsNothing);
      expect(find.text('Arrêté'), findsOneWidget);
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(repository.shutdown);
    });

    testWidgets(
      'should localize errors and start again without restoring old contacts',
      (tester) async {
        final source = TestRadarSource();
        final repository = RadarRepository(source);
        await tester.pumpWidget(
          ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(locale: Locale('en')),
          ),
        );
        await tester.pumpAndSettle();
        await tester.tap(find.byKey(const ValueKey('capture-toggle')));
        await tester.pumpAndSettle();
        source.snapshot(1, [testPlayer()]);
        source.emit({
          'type': 'status',
          'status': 'error',
          'code': 'vendor_integrity_error',
        });
        await tester.pump();
        expect(
          find.text('The decoder files do not match this version.'),
          findsOneWidget,
        );
        expect(find.text('Петоводка'), findsNothing);
        for (final code in [1, 2]) {
          expect(
            tester
                .widget<IconButton>(find.byKey(ValueKey('faction-sound-$code')))
                .onPressed,
            isNull,
          );
        }
        expect(find.byKey(const ValueKey('retry')), findsNothing);
        await tester.tap(find.byKey(const ValueKey('capture-toggle')));
        await tester.pumpAndSettle();
        expect(repository.current.captureRequested, isTrue);
        expect(source.commands.last, {'command': 'start', 'auto': true});
        expect(find.text('0 players displayed'), findsOneWidget);
        await tester.pumpWidget(const SizedBox.shrink());
        await tester.runAsync(repository.shutdown);
      },
    );

    testWidgets('should remain scrollable at minimum size with large text', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(320, 340);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      await tester.pumpWidget(
        ProviderScope(
          overrides: [radarRepositoryProvider.overrideWithValue(repository)],
          child: const RadarApp(locale: Locale('fr')),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.byType(CustomScrollView), findsOneWidget);
      await tester.scrollUntilVisible(
        find.byKey(const ValueKey('capture-toggle')),
        150,
        scrollable: find.byType(Scrollable),
      );
      await tester.pumpAndSettle();
      final notice = find.byKey(const ValueKey('observation-notice'));
      final toggle = find.byKey(const ValueKey('capture-toggle'));
      expect(
        tester.getBottomLeft(notice).dy,
        lessThan(tester.getTopLeft(toggle).dy),
      );
      await tester.tap(toggle);
      await tester.pumpAndSettle();
      source.snapshot(1, [
        for (var i = 1; i <= 20; i++)
          testPlayer(
            key: 'large:$i',
            faction: i <= 10 ? 1 : 2,
            lastAppearanceSequence: i,
          ),
      ]);
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        toggle,
        150,
        scrollable: find.byType(Scrollable),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(toggle.hitTestable(), findsOneWidget);
      await tester.tap(toggle);
      await tester.pumpAndSettle();
      expect(repository.current.players, isEmpty);

      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(repository.shutdown);
    });

    testWidgets('should render the six capture fixtures with compact rows', (
      tester,
    ) async {
      if (const bool.fromEnvironment('RADAR_WRITE_PREVIEW')) {
        final loader = FontLoader('Roboto');
        loader.addFont(
          Future.value(
            ByteData.sublistView(
              File(r'C:\Windows\Fonts\segoeui.ttf').readAsBytesSync(),
            ),
          ),
        );
        await tester.runAsync(loader.load);
        final icons = FontLoader('MaterialIcons');
        icons.addFont(rootBundle.load('fonts/MaterialIcons-Regular.otf'));
        await tester.runAsync(icons.load);
        tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
          const MethodChannel('window_manager'),
          (call) async => false,
        );
        addTearDown(
          () => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
            const MethodChannel('window_manager'),
            null,
          ),
        );
      }

      tester.view.physicalSize = const Size(
        390,
        bool.fromEnvironment('RADAR_WRITE_PREVIEW') ? 600 : 560,
      );
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final source = TestRadarSource();
      final repository = RadarRepository(source);
      final previewKey = GlobalKey();
      await tester.pumpWidget(
        RepaintBoundary(
          key: previewKey,
          child: ProviderScope(
            overrides: [radarRepositoryProvider.overrideWithValue(repository)],
            child: const RadarApp(
              locale: Locale('fr'),
              manageWindow: bool.fromEnvironment('RADAR_WRITE_PREVIEW'),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      if (const bool.fromEnvironment('RADAR_WRITE_PREVIEW')) {
        final assets =
            jsonDecode(File('assets/icons/manifest.json').readAsStringSync())
                as Map;
        final context = tester.element(find.byType(Scaffold));
        await tester.runAsync(() async {
          for (final entry in assets['assets'] as List) {
            await precacheImage(AssetImage(entry['file'] as String), context);
          }
          await precacheImage(
            const AssetImage('assets/branding/logo.png'),
            context,
          );
        });
        await tester.pumpAndSettle();
      }
      final toggle = find.byKey(const ValueKey('capture-toggle'));
      final notice = find.byKey(const ValueKey('observation-notice'));
      expect(
        tester.getBottomLeft(notice).dy,
        lessThan(tester.getTopLeft(toggle).dy),
      );
      expect(toggle.hitTestable(), findsOneWidget);
      await tester.tap(toggle);
      await tester.pumpAndSettle();
      final report =
          jsonDecode(
                File(
                  'test/fixtures/capture_roster_snapshots.json',
                ).readAsStringSync(),
              )
              as Map;
      final cases = report['cases'] as List;
      expect(cases, hasLength(6));
      const expectedCounts = [0, 0, 1, 9, 0, 0];
      for (var index = 0; index < cases.length; index++) {
        final contacts = <Map<String, Object?>>[];
        for (final stream in (cases[index]['actual'] as Map).entries) {
          for (final value in stream.value['final_contacts'] as List) {
            final fields = Map<String, Object?>.from(value as Map);
            contacts.add({
              ...fields,
              'key': '${stream.key}:${fields['entityId']}',
            });
          }
        }
        source.snapshot(index + 1, contacts);
        await tester.pumpAndSettle();
        expect(find.byType(PlayerRow), findsNWidgets(expectedCounts[index]));
        for (final row in tester.widgetList<PlayerRow>(
          find.byType(PlayerRow),
        )) {
          expect(
            tester.getSize(find.byKey(ValueKey(row.contact.key))).height,
            28,
          );
        }
        if (index == 3 && const bool.fromEnvironment('RADAR_WRITE_PREVIEW')) {
          final boundary =
              previewKey.currentContext!.findRenderObject()!
                  as RenderRepaintBoundary;
          await tester.runAsync(() async {
            final image = await boundary.toImage();
            final bytes = await image.toByteData(
              format: ui.ImageByteFormat.png,
            );
            final preview = File('build/previews/sound_controls_populated.png');
            await preview.parent.create(recursive: true);
            await preview.writeAsBytes(bytes!.buffer.asUint8List());
            image.dispose();
          });
          await tester.tap(find.byKey(const ValueKey('faction-sound-1')));
          await tester.pumpAndSettle();
          expect(repository.current.elySoundEnabled, isFalse);
          expect(repository.current.asmoSoundEnabled, isTrue);
          await tester.runAsync(() async {
            final image = await boundary.toImage();
            final bytes = await image.toByteData(
              format: ui.ImageByteFormat.png,
            );
            final preview = File('build/previews/sound_controls_ely_muted.png');
            await preview.writeAsBytes(bytes!.buffer.asUint8List());
            image.dispose();
          });
        }
        expect(tester.takeException(), isNull);
      }
      await tester.pumpWidget(const SizedBox.shrink());
      await tester.runAsync(repository.shutdown);
    });
  });
}
