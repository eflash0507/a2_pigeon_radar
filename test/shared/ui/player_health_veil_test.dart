import 'dart:typed_data';
import 'dart:ui' as ui;

import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_appearance.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_health.dart';
import 'package:a2_ef_radar/shared/ui/molecules/player_row.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';

import 'player_row_test.dart' show contact, harness;

RadarHealth _health(String? hp, String? maximum, num? percent) =>
    RadarHealth.fromJson({'hp': hp, 'hpMax': maximum, 'hpPercent': percent});

const _appearance = RadarAppearance(
  hp: '1000',
  hpMax: '1000',
  hpPercent: 100,
  cp: 141105,
  gs: 2319,
  pvpRankCode: 8,
  buffCount: 18,
);

Rect _backgroundClip(WidgetTester tester) {
  final target = find.byKey(const ValueKey('health-background-clip'));
  final clip = tester.widget<ClipRect>(target);
  return clip.clipper!.getClip(tester.getSize(target));
}

typedef _Pixels = ({Uint8List rgba, int width, int height});

Future<_Pixels> _pixels(WidgetTester tester, GlobalKey key) async {
  final boundary =
      key.currentContext!.findRenderObject()! as RenderRepaintBoundary;
  final result = await tester.runAsync(() async {
    final image = await boundary.toImage(pixelRatio: 1);
    try {
      final bytes = await image.toByteData(format: ui.ImageByteFormat.rawRgba);
      return (
        rgba: Uint8List.fromList(
          bytes!.buffer.asUint8List(bytes.offsetInBytes, bytes.lengthInBytes),
        ),
        width: image.width,
        height: image.height,
      );
    } finally {
      image.dispose();
    }
  });
  return result!;
}

List<int> _pixel(_Pixels pixels, int x, int y) {
  final start = (y * pixels.width + x) * 4;
  return pixels.rgba.sublist(start, start + 4);
}

Future<void> _paintHealth(
  WidgetTester tester,
  GlobalKey boundary,
  int hp, {
  Color? parentColor,
}) async {
  Widget child = PlayerRow(
    contact: contact(
      RadarClass.gladiator,
      appearance: _appearance,
      health: _health('$hp', '1000', hp / 10),
    ),
  );
  if (parentColor != null) child = ColoredBox(color: parentColor, child: child);
  await tester.pumpWidget(
    harness(RepaintBoundary(key: boundary, child: child), width: 366),
  );
  await tester.pumpAndSettle();
}

void main() {
  for (final width in [296.0, 366.0]) {
    testWidgets('lost health uses the full row from the right at width $width', (
      tester,
    ) async {
      Element? original;
      double? originalHeight;
      for (final hp in [
        1000,
        990,
        980,
        970,
        1000,
        930,
        900,
        500,
        995,
        0,
        1000,
      ]) {
        await tester.pumpWidget(
          harness(
            PlayerRow(
              key: const ValueKey('player'),
              contact: contact(
                RadarClass.gladiator,
                appearance: _appearance,
                health: _health('$hp', '1000', hp / 10),
              ),
            ),
            width: width,
          ),
        );
        await tester.pump();
        original ??= tester.element(find.byType(PlayerRow));
        expect(tester.element(find.byType(PlayerRow)), same(original));
        final row = tester.getRect(find.byType(PlayerRow));
        originalHeight ??= row.height;
        expect(row.height, originalHeight);
        final clipTarget = find.byKey(const ValueKey('health-background-clip'));
        final painted = _backgroundClip(tester);
        expect(painted.left, 0);
        expect(painted.width, closeTo(width * hp / 1000, 1e-8));
        expect(painted.top, 0);
        expect(painted.height, row.height);
        // The gradient keeps the original width; clipping must not stretch it.
        expect(
          tester.getSize(find.byKey(const ValueKey('health-background'))),
          row.size,
        );
        final textPosition = tester.getCenter(find.text('2319'));
        expect(row.contains(textPosition), isTrue);
        expect(
          find.ancestor(
            of: clipTarget,
            matching: find.byWidgetPredicate(
              (widget) => widget is IgnorePointer && widget.ignoring,
            ),
          ),
          findsOneWidget,
        );
        expect(find.byKey(const ValueKey('health-loss-veil')), findsNothing);
        // A direct update/heal is immediate; no artificial tween or timer.
        expect(tester.binding.transientCallbackCount, 0);
        expect(
          find.byType(PlayerRow),
          findsOneWidget,
        ); // Zero HP is not removal.
        expect(tester.takeException(), isNull);
      }
    });
  }

  testWidgets(
    'fraction uses raw integers including fractional and i64 health',
    (tester) async {
      for (final (hp, maximum) in [
        ('1', '3'),
        ('299', '300'),
        ('9223372036854775806', '9223372036854775807'),
      ]) {
        final current = BigInt.parse(hp);
        final total = BigInt.parse(maximum);
        await tester.pumpWidget(
          harness(
            PlayerRow(
              contact: contact(
                RadarClass.cleric,
                appearance: _appearance,
                health: _health(
                  hp,
                  maximum,
                  100 * current.toDouble() / total.toDouble(),
                ),
              ),
            ),
            width: 366,
          ),
        );
        final size = tester.getSize(find.byType(PlayerRow));
        final exactLoss = (total - current).toDouble() / total.toDouble();
        final clip = _backgroundClip(tester);
        expect(clip.width, size.width * (1 - exactLoss));
        expect(clip.height, size.height);
        expect(tester.takeException(), isNull);
      }
    },
  );

  testWidgets(
    'max-only changes alter the transparent region and unknown values retain full background',
    (tester) async {
      for (final (health, expected) in <(RadarHealth, double?)>[
        (_health('500', '1000', 50), 0.5),
        (_health('500', '2000', 25), 0.75),
        (_health('500', null, null), null),
        (_health(null, '1000', null), null),
        (_health('500', '0', null), null),
        (_health('1001', '1000', null), null),
        (_health(null, null, null), null),
      ]) {
        await tester.pumpWidget(
          harness(
            PlayerRow(
              contact: contact(
                RadarClass.cleric,
                appearance: const RadarAppearance(
                  hp: '100',
                  hpMax: '1000',
                  hpPercent: 10,
                ),
                health: health,
              ),
            ),
            width: 366,
          ),
        );
        final clip = _backgroundClip(tester);
        expect(clip.width, closeTo(366 * (1 - (expected ?? 0)), 1e-8));
        expect(clip.height, tester.getSize(find.byType(PlayerRow)).height);
        expect(tester.takeException(), isNull);
      }
    },
  );

  testWidgets(
    'appearance fallback is used only when coherent and no health exists',
    (tester) async {
      for (final (appearance, expected) in <(RadarAppearance?, double?)>[
        (null, null),
        (const RadarAppearance(hp: '500', hpMax: '1000', hpPercent: 50), 0.5),
        (
          const RadarAppearance(hp: '1001', hpMax: '1000', hpPercent: 100.1),
          null,
        ),
        (const RadarAppearance(hp: '500'), null),
      ]) {
        await tester.pumpWidget(
          harness(
            PlayerRow(
              contact: contact(RadarClass.cleric, appearance: appearance),
            ),
            width: 366,
          ),
        );
        final clip = _backgroundClip(tester);
        expect(clip.width, closeTo(366 * (1 - (expected ?? 0)), 1e-8));
        expect(clip.height, tester.getSize(find.byType(PlayerRow)).height);
        expect(tester.takeException(), isNull);
      }
    },
  );

  testWidgets(
    'lost background has zero alpha while text and gradient are preserved',
    (tester) async {
      final boundary = GlobalKey();
      await _paintHealth(tester, boundary, 1000);
      final full = await _pixels(tester, boundary);
      final gs = tester
          .getRect(find.text('2319'))
          .shift(-tester.getTopLeft(find.byKey(boundary)));
      expect(_pixel(full, 100, 1).last, 255);
      expect(_pixel(full, 300, 1).last, 255);

      await _paintHealth(tester, boundary, 500);
      final half = await _pixels(tester, boundary);
      expect(half.width, full.width);
      expect(half.height, full.height);
      expect(_pixel(half, 100, 1), _pixel(full, 100, 1));
      expect(_pixel(half, 300, 1).last, 0);
      // The full-size gradient must not be re-scaled to the remaining half.
      expect(_pixel(half, 170, 1), _pixel(full, 170, 1));

      await _paintHealth(tester, boundary, 0);
      final empty = await _pixels(tester, boundary);
      expect(_pixel(empty, 100, 1).last, 0);
      expect(_pixel(empty, 300, 1).last, 0);
      expect(find.text('2319'), findsOneWidget);
      expect(find.byType(PlayerRow), findsOneWidget);
      // Full-opacity GS glyph pixels remain exactly white over the cleared area.
      var checkedGlyphPixels = 0;
      for (var y = gs.top.ceil(); y < gs.bottom.floor(); y++) {
        for (var x = gs.left.ceil(); x < gs.right.floor(); x++) {
          final pixel = _pixel(full, x, y);
          if (pixel.every((channel) => channel == 255)) {
            expect(_pixel(empty, x, y), pixel);
            checkedGlyphPixels++;
          }
        }
      }
      expect(checkedGlyphPixels, greaterThan(0));
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'lost area reveals the exact parent color rather than a transparent overlay',
    (tester) async {
      final boundary = GlobalKey();
      for (final (parent, rgba) in <(Color, List<int>)>[
        (const Color(0xff35115f), [53, 17, 95, 255]),
        (const Color(0xff16492b), [22, 73, 43, 255]),
      ]) {
        await _paintHealth(tester, boundary, 500, parentColor: parent);
        final pixels = await _pixels(tester, boundary);
        expect(_pixel(pixels, 300, 1), rgba);
        expect(_pixel(pixels, 100, 1), isNot(rgba));
      }
      expect(tester.takeException(), isNull);
    },
  );
}
