import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:responsive_framework/responsive_framework.dart';

import '../l10n/generated/app_localizations.dart';
import 'router/app_router.dart';
import 'theme/app_theme.dart';
import 'window_layout.dart';

class RadarApp extends ConsumerWidget {
  const RadarApp({super.key, this.manageWindow = false, this.locale});
  final bool manageWindow;
  final Locale? locale;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return MaterialApp.router(
      debugShowCheckedModeBanner: false,
      onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
      theme: buildAppTheme(),
      locale: locale,
      localizationsDelegates: AppLocalizations.localizationsDelegates,
      supportedLocales: AppLocalizations.supportedLocales,
      routerConfig: ref.watch(appRouterProvider(manageWindow)),
      builder:
          (context, child) => ResponsiveBreakpoints.builder(
            breakpoints: const [
              Breakpoint(start: 0, end: radarWideBreakpoint - 1, name: MOBILE),
              Breakpoint(
                start: radarWideBreakpoint,
                end: double.infinity,
                name: DESKTOP,
              ),
            ],
            child: child ?? const SizedBox.shrink(),
          ),
    );
  }
}
