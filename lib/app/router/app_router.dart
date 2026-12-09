import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../features/radar/presentation/pages/radar_page.dart';
import '../shell/app_shell.dart';
import 'route_names.dart';
import 'route_paths.dart';

final appRouterProvider = Provider.autoDispose.family<GoRouter, bool>((
  ref,
  manageWindow,
) {
  final router = GoRouter(
    initialLocation: RoutePaths.radar,
    routes: [
      ShellRoute(
        builder:
            (context, state, child) =>
                AppShell(manageWindow: manageWindow, child: child),
        routes: [
          GoRoute(
            path: RoutePaths.radar,
            name: RouteNames.radar,
            builder: (context, state) => RadarPage(manageWindow: manageWindow),
          ),
        ],
      ),
    ],
    // This local one-page application has no external navigation surface.
    onException: (context, state, router) => router.go(RoutePaths.radar),
  );
  ref.onDispose(router.dispose);
  return router;
});
