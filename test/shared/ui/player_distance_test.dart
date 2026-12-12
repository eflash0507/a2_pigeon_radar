import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import '../../features/radar/radar_contact_test.dart' show appearanceFields;
import '../../features/radar/radar_distance_test.dart' show distanceFields;
import '../../features/radar/radar_repository_test.dart' show testPlayer;
import 'player_row_test.dart' show harness;

double get _now => DateTime.now().microsecondsSinceEpoch / 1000000;
RadarContact _contact([Map<String, Object?>? distance]) =>
    RadarContact.fromJson({
      ...testPlayer(name: 'Test Ely'),
      'appearance': {
        ...appearanceFields(),
        'inCombat': true,
        'movementCode': 8,
      },
      if (distance != null) 'distance': distance,
    });

void main() {
  for (final locale in ['fr', 'en']) {
    testWidgets('distance before CP is visible and accessible in $locale', (
      tester,
    ) async {
      final semantics = tester.ensureSemantics();
      await tester.pumpWidget(
        harness(
          PlayerRow(contact: _contact(distanceFields(at: _now))),
          width: 366,
          locale: locale,
        ),
      );
      await tester.pumpAndSettle();
      final distance = find.byKey(const ValueKey('player-distance-value'));
      final cp = find.byKey(const ValueKey('appearance-cp-icon'));
      expect(find.text('≈23m'), findsOneWidget);
      expect(tester.getRect(distance).right, lessThan(tester.getRect(cp).left));
      expect(
        tester.getRect(distance).center.dy,
        closeTo(tester.getRect(cp).center.dy, .1),
      );
      final tooltip = tester.widget<Tooltip>(
        find.byKey(const ValueKey('player-distance-tooltip')),
      );
      expect(tooltip.message, contains('2A 38'));
      expect(tooltip.message, contains('1B 37'));
      expect(tooltip.message, contains('100'));
      expect(find.bySemanticsLabel(RegExp('≈23m')), findsWidgets);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      semantics.dispose();
    });
  }

  testWidgets(
    'old distance is marked then replaced and missing never shows zero',
    (tester) async {
      final old = {
        ...distanceFields(at: _now),
        'ownAgeSeconds': 12.0,
        'state': 'old',
      };
      await tester.pumpWidget(
        harness(PlayerRow(contact: _contact(old)), width: 366),
      );
      await tester.pumpAndSettle();
      expect(find.text('≈23m*'), findsOneWidget);
      expect(
        tester.widget<Text>(find.text('≈23m*')).style!.color,
        const Color(0xffffd27a),
      );
      await tester.pumpWidget(
        harness(
          PlayerRow(
            contact: _contact({
              ...distanceFields(at: _now),
              'approximateMeters': 0,
            }),
          ),
          width: 366,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('≈0m'), findsOneWidget);
      expect(find.text('≈23m*'), findsNothing);
      await tester.pumpWidget(
        harness(
          PlayerRow(
            contact: _contact({
              ...distanceFields(at: _now),
              'approximateMeters': null,
              'state': 'missing',
              'ownAgeSeconds': null,
            }),
          ),
          width: 366,
        ),
      );
      await tester.pumpAndSettle();
      expect(find.text('—m'), findsOneWidget);
      expect(find.text('≈0m'), findsNothing);
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );

  testWidgets('expired heartbeat cannot leave a numeric badge on screen', (
    tester,
  ) async {
    await tester.pumpWidget(
      harness(
        PlayerRow(contact: _contact(distanceFields(at: _now - 4))),
        width: 366,
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('—m'), findsOneWidget);
    expect(
      tester
          .widget<Tooltip>(
            find.byKey(const ValueKey('player-distance-tooltip')),
          )
          .message,
      contains('plus de 3 s'),
    );
    await tester.pumpWidget(const SizedBox.shrink());
  });

  testWidgets(
    'legacy cards are unchanged and distance rows reflow without overflow',
    (tester) async {
      await tester.pumpWidget(
        harness(PlayerRow(contact: _contact()), width: 366),
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('player-distance-value')), findsNothing);
      final height = tester.getSize(find.byType(PlayerRow)).height;
      await tester.pumpWidget(
        harness(
          PlayerRow(contact: _contact(distanceFields(at: _now))),
          width: 366,
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.getSize(find.byType(PlayerRow)).height, height);
      for (final (width, scale) in [(240.0, 1.0), (320.0, 1.0), (366.0, 2.0)]) {
        await tester.pumpWidget(
          harness(
            PlayerRow(contact: _contact(distanceFields(at: _now))),
            width: width,
            scale: scale,
          ),
        );
        await tester.pumpAndSettle();
        expect(find.text('≈23m'), findsOneWidget);
        expect(tester.takeException(), isNull);
      }
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );
}
