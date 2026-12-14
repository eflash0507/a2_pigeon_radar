import 'dart:io';

import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_state.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:a2_ef_radar/shared/ui/organisms/player_list.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../features/radar/radar_contact_test.dart' show appearanceFields;
import '../../features/radar/radar_repository_test.dart' show testPlayer;
import 'player_row_test.dart' show harness;

RadarContact _player(String name, {String? guild}) => RadarContact.fromJson({
  ...testPlayer(name: name, key: name),
  'appearance': {...appearanceFields(), if (guild != null) 'guildName': guild},
});

Widget _list(bool raid) => harness(
  CustomScrollView(
    slivers: [
      PlayerList(
        raid: raid,
        groups: RadarGroupedList.fromContacts(
          [_player('Alpha'), _player('Beta')],
          ownFactionCode: 2,
          visibleLimit: raid ? 16 : 10,
        ),
        elySoundEnabled: true,
        asmoSoundEnabled: true,
        canChangeSound: true,
        onFactionSoundChanged: (_, _) {},
      ),
    ],
  ),
  width: raid ? 1560 : 366,
);

void main() {
  group('Windows', _windowsTests, skip: !Platform.isWindows);
}

void _windowsTests() {
  const channel = MethodChannel('a2_pigeon_radar/player_tooltip');
  const outside = Offset(5, 400);
  const wait = Duration(milliseconds: 350);
  final calls = <MethodCall>[];
  Iterable<MethodCall> shows() => calls.where((c) => c.method == 'show');
  late bool fits;

  setUp(() {
    calls.clear();
    fits = true;
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, (call) async {
          calls.add(call);
          return call.method == 'show' ? fits : null;
        });
  });

  Future<TestGesture> mouse(WidgetTester tester, Widget content) async {
    tester.view.devicePixelRatio = 1.5;
    tester.view.physicalSize = const Size(2400, 900);
    addTearDown(tester.view.resetDevicePixelRatio);
    addTearDown(tester.view.resetPhysicalSize);
    await tester.pumpWidget(content);
    await tester.pumpAndSettle();
    final cursor = await tester.createGesture(kind: PointerDeviceKind.mouse);
    await cursor.addPointer(location: outside);
    addTearDown(cursor.removePointer);
    return cursor;
  }

  for (final raid in [false, true]) {
    testWidgets('one detail tooltip per ${raid ? 'Raid' : 'Farm'} hover', (
      tester,
    ) async {
      final cursor = await mouse(tester, _list(raid));
      final row = find.byKey(const ValueKey('Alpha'));
      final rect = tester.getRect(row);
      final alpha = tester.getCenter(find.text('Alpha'));
      await cursor.moveTo(alpha);
      await tester.pump(wait);
      await tester.pumpAndSettle();
      final first = shows().single.arguments as Map;
      expect(first['text'], startsWith('Alpha — '));
      expect(first['text'], contains('Guilde témoin'));
      expect(first['centerY'], closeTo(rect.center.dy * 1.5, 1));
      expect(
        find.text(first['text'] as String, findRichText: true),
        findsNothing,
      );
      expect(tester.getRect(row), rect);

      await cursor.moveTo(tester.getCenter(find.text('Beta')));
      await tester.pump(wait);
      await tester.pumpAndSettle();
      final second = shows().last.arguments as Map;
      expect(second['text'], startsWith('Beta — '));
      expect(
        calls.any((c) => c.method == 'hide' && c.arguments == first['id']),
        isTrue,
      );
      await cursor.moveTo(outside);
      await tester.pump();
      expect(calls.last.method, 'hide');
      expect(calls.last.arguments, second['id']);
    });
  }

  testWidgets('a removed contact cannot leave a floating tooltip', (
    tester,
  ) async {
    final cursor = await mouse(tester, _list(false));
    await cursor.moveTo(tester.getCenter(find.text('Alpha')));
    await tester.pump(wait);
    await tester.pumpAndSettle();
    final id = (shows().single.arguments as Map)['id'];
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pumpAndSettle();
    expect(calls.last.method, 'hide');
    expect(calls.last.arguments, id);
  });

  testWidgets(
    'moving over CP only shows the short tooltip, then the next player',
    (tester) async {
      final cursor = await mouse(tester, _list(false));
      await cursor.moveTo(tester.getCenter(find.text('Alpha')));
      await tester.pump(wait);
      await tester.pumpAndSettle();
      final id = (shows().single.arguments as Map)['id'];
      await cursor.moveTo(
        tester.getCenter(
          find.byKey(const ValueKey('appearance-cp-icon')).first,
        ),
      );
      await tester.pump(wait);
      await tester.pumpAndSettle();
      expect(shows(), hasLength(1));
      expect(calls.last.method, 'hide');
      expect(calls.last.arguments, id);
      expect(find.text('CP', findRichText: true), findsOneWidget);
      await cursor.moveTo(tester.getCenter(find.text('Beta')));
      await tester.pump(wait);
      await tester.pumpAndSettle();
      expect((shows().last.arguments as Map)['text'], startsWith('Beta — '));
      expect(find.text('CP', findRichText: true), findsNothing);
    },
  );

  testWidgets('a hovered card refreshes only when its details change', (
    tester,
  ) async {
    Widget profile(String guild) =>
        harness(PlayerRow(contact: _player('Alpha', guild: guild)), width: 366);
    final cursor = await mouse(tester, profile('Original'));
    await cursor.moveTo(tester.getCenter(find.text('Alpha')));
    await tester.pump(wait);
    await tester.pumpAndSettle();
    await tester.pumpWidget(profile('Original'));
    await tester.pumpAndSettle();
    expect(shows(), hasLength(1));
    await tester.pumpWidget(profile('Updated'));
    await tester.pumpAndSettle();
    expect(shows(), hasLength(2));
    expect((shows().last.arguments as Map)['text'], contains('Updated'));
    expect(find.textContaining('Alpha — ', findRichText: true), findsNothing);
    await cursor.moveTo(outside);
    await tester.pump();
    expect(calls.last.method, 'hide');
    expect(calls.last.arguments, (shows().last.arguments as Map)['id']);
  });

  for (final frozen in [false, true]) {
    testWidgets(
      frozen
          ? 'history suppresses row details but preserves icon hints'
          : 'live details fall back to Flutter when neither side fits',
      (tester) async {
        fits = false;
        final cursor = await mouse(
          tester,
          harness(
            PlayerRow(
              contact: _player('Alpha'),
              frozenAt: frozen ? 1000 : null,
            ),
            width: 366,
          ),
        );
        await cursor.moveTo(tester.getCenter(find.text('Alpha')));
        await tester.pump(wait);
        await tester.pumpAndSettle();
        expect(shows(), hasLength(frozen ? 0 : 1));
        expect(
          find.textContaining('Alpha — ', findRichText: true),
          frozen ? findsNothing : findsOneWidget,
        );
        if (frozen) {
          expect(calls, isEmpty);
          await cursor.moveTo(
            tester.getCenter(find.byKey(const ValueKey('appearance-cp-icon'))),
          );
          await tester.pump(wait);
          await tester.pumpAndSettle();
          expect(find.text('CP', findRichText: true), findsOneWidget);
          expect(calls, isEmpty);
        }
      },
    );
  }
}
