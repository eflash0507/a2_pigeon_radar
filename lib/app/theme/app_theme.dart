import 'package:flutter/material.dart';

const appWindowBackground = Color(0xff191928);

// User-provided presentation colors, independent of network class inference.
const radarClassBackgrounds = <String, Color>{
  'gladiator': Color(0xff22899b),
  'templar': Color(0xff596aaa),
  'ranger': Color(0xff4b9361),
  'assassin': Color(0xff679343),
  'sorcerer': Color(0xff6e5ba6),
  'cleric': Color(0xffa98d37),
  'elementalist': Color(0xff8e4ba0),
  'chanter': Color(0xffa76b34),
  'fighter': Color(0xffc78480),
};

Color radarClassBackground(String classKey, ColorScheme scheme) =>
    radarClassBackgrounds[classKey] ?? scheme.surfaceContainer;

const radarPlayerForeground = Colors.white;
const radarHpValueForeground = Color(0xffff5252);
// Dominant cyan sampled from the user's CP reference image.
const radarCpValueForeground = Color(0xff34f1ee);

LinearGradient radarClassGradient(Color background) => LinearGradient(
  begin: Alignment.centerLeft,
  end: Alignment.centerRight,
  colors: [Color.lerp(Colors.black, background, 0.35)!, background],
);

ThemeData buildAppTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: const Color(0xff3ad092),
    brightness: Brightness.dark,
    surface: appWindowBackground,
  ).copyWith(
    primary: const Color(0xff3ad092),
    secondary: const Color(0xffa0c3f5),
    tertiary: const Color(0xffff8057),
    surfaceContainer: const Color(0xff272744),
  );
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: scheme.surface,
    appBarTheme: AppBarTheme(
      backgroundColor: scheme.surface,
      foregroundColor: scheme.onSurface,
      centerTitle: false,
      elevation: 0,
      toolbarHeight: 48,
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: scheme.surfaceContainer,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(10)),
      contentPadding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(88, 42),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
      ),
    ),
    dividerTheme: DividerThemeData(color: scheme.outlineVariant),
    visualDensity: VisualDensity.compact,
  );
}
