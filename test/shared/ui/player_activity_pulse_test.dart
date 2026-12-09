import 'package:a2_ef_radar/features/radar/domain/models/radar_appearance.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'player_row_test.dart' show harness;

const _details = RadarAppearance(cp: 122397, gs: 2319, buffCount: 18);

Future<void> _show(
  WidgetTester tester, {
  bool? flying,
  bool? combat,
  String contactKey = 'test/1/1',
  int sequence = 1,
  bool disableAnimations = false,
  bool tickersEnabled = true,
}) async {
  final contact = RadarContact(
    key: contactKey,
    entityId: 1,
    name: 'Témoin',
    factionCode: 1,
    classCode: 5,
    characterClass: RadarClass.gladiator,
    lastAppearanceSequence: sequence,
    appearance: _details,
    activity: (inCombat: combat, isFlying: flying),
  );
  await tester.pumpWidget(
    harness(
      Builder(
        builder:
            (context) => MediaQuery(
              data: MediaQuery.of(
                context,
              ).copyWith(disableAnimations: disableAnimations),
              child: TickerMode(
                enabled: tickersEnabled,
                child: PlayerRow(contact: contact),
              ),
            ),
      ),
      width: 326,
    ),
  );
  // Start newly scheduled tickers without advancing the measured interval.
  await tester.pump();
}

double _scale(WidgetTester tester, String state) =>
    tester
        .widget<ScaleTransition>(
          find.descendant(
            of: find.byKey(ValueKey('activity-$state-slot')),
            matching: find.byType(ScaleTransition),
            matchRoot: true,
          ),
        )
        .scale
        .value;

void _expectFixed(WidgetTester tester) {
  expect(_scale(tester, 'flight'), 1);
  expect(_scale(tester, 'combat'), 1);
  expect(tester.takeException(), isNull);
}

void _expectPulsing(WidgetTester tester, String state) {
  expect(_scale(tester, state), greaterThan(1));
  expect(_scale(tester, state), lessThanOrEqualTo(1.300001));
}

void main() {
  testWidgets(
    'arrival and unknown-to-active do not suggest an observed entry',
    (tester) async {
      await _show(tester, flying: true, combat: true);
      await tester.pump(const Duration(milliseconds: 150));
      _expectFixed(tester);

      await _show(tester);
      await _show(tester, flying: true, combat: true);
      await tester.pump(const Duration(milliseconds: 150));
      _expectFixed(tester);
      expect(find.byKey(const ValueKey('appearance-flight')), findsOneWidget);
      expect(find.byIcon(Icons.sports_martial_arts), findsOneWidget);
    },
  );

  for (final state in ['flight', 'combat']) {
    testWidgets('$state pulses once without restarting on repeated updates', (
      tester,
    ) async {
      final flight = state == 'flight';
      await _show(tester, flying: false, combat: false);
      await _show(tester, flying: flight, combat: !flight);
      await tester.pump(const Duration(milliseconds: 150));
      _expectPulsing(tester, state);
      expect(_scale(tester, flight ? 'combat' : 'flight'), 1);

      await _show(tester, flying: flight, combat: !flight);
      await tester.pump(const Duration(milliseconds: 500));
      _expectFixed(tester);

      // Repeated snapshots after completion must not start another cycle.
      await _show(tester, flying: flight, combat: !flight);
      await tester.pump(const Duration(milliseconds: 150));
      _expectFixed(tester);
    });
  }

  testWidgets(
    'both indicators activate independently and finish after 600 ms',
    (tester) async {
      await _show(tester, flying: false, combat: false);
      await _show(tester, flying: true, combat: false);
      await tester.pump(const Duration(milliseconds: 300));
      _expectPulsing(tester, 'flight');
      expect(_scale(tester, 'combat'), 1);

      await _show(tester, flying: true, combat: true);
      await tester.pump(const Duration(milliseconds: 300));
      expect(_scale(tester, 'flight'), 1);
      _expectPulsing(tester, 'combat');
      await tester.pump(const Duration(milliseconds: 300));
      _expectFixed(tester);
    },
  );

  for (final next in <bool?>[false, null]) {
    testWidgets('received $next interrupts both pulses immediately', (
      tester,
    ) async {
      await _show(tester, flying: false, combat: false);
      await _show(tester, flying: true, combat: true);
      await tester.pump(const Duration(milliseconds: 150));
      _expectPulsing(tester, 'flight');
      _expectPulsing(tester, 'combat');

      await _show(tester, flying: next, combat: next);
      _expectFixed(tester);
      expect(find.byKey(const ValueKey('appearance-flight')), findsNothing);
      expect(find.byIcon(Icons.sports_martial_arts), findsNothing);
      expect(
        find.byIcon(Icons.shield_outlined),
        next == false ? findsOneWidget : findsNothing,
      );
      await tester.pump(const Duration(milliseconds: 700));
      _expectFixed(tester);
    });
  }

  for (final replaceIdentity in [true, false]) {
    testWidgets(
      '${replaceIdentity ? 'another contact' : 'a new appearance'} resets animation history',
      (tester) async {
        final nextKey = replaceIdentity ? 'test/1/2' : 'test/1/1';
        final nextSequence = replaceIdentity ? 1 : 2;
        await _show(tester, flying: false, combat: false);
        await _show(
          tester,
          flying: true,
          combat: true,
          contactKey: nextKey,
          sequence: nextSequence,
        );
        await tester.pump(const Duration(milliseconds: 150));
        _expectFixed(tester);

        await _show(tester, flying: false, combat: false);
        await _show(tester, flying: true, combat: true);
        await tester.pump(const Duration(milliseconds: 150));
        _expectPulsing(tester, 'flight');
        await _show(
          tester,
          flying: true,
          combat: true,
          contactKey: nextKey,
          sequence: nextSequence,
        );
        _expectFixed(tester);
      },
    );
  }

  for (final reduceMotion in [true, false]) {
    testWidgets(
      '${reduceMotion ? 'reduced motion' : 'muted tickers'} prevents and cancels pulses',
      (tester) async {
        Future<void> show(bool active, {required bool suppressed}) => _show(
          tester,
          flying: active,
          combat: active,
          disableAnimations: reduceMotion && suppressed,
          tickersEnabled: reduceMotion || !suppressed,
        );

        await show(false, suppressed: true);
        await show(true, suppressed: true);
        await tester.pump(const Duration(milliseconds: 150));
        _expectFixed(tester);

        // Enabling animation does not turn the existing state into an entry.
        await show(true, suppressed: false);
        await tester.pump(const Duration(milliseconds: 150));
        _expectFixed(tester);

        await show(false, suppressed: false);
        await show(true, suppressed: false);
        await tester.pump(const Duration(milliseconds: 150));
        _expectPulsing(tester, 'flight');
        _expectPulsing(tester, 'combat');
        await show(true, suppressed: true);
        _expectFixed(tester);
        await show(true, suppressed: false);
        await tester.pump(const Duration(milliseconds: 150));
        _expectFixed(tester);
      },
    );
  }

  testWidgets('removing a pulsing row releases its tickers', (tester) async {
    await _show(tester, flying: false, combat: false);
    await _show(tester, flying: true, combat: true);
    await tester.pump(const Duration(milliseconds: 150));
    _expectPulsing(tester, 'flight');
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pump(const Duration(seconds: 1));
    expect(tester.takeException(), isNull);
    expect(tester.binding.transientCallbackCount, 0);
  });
}
