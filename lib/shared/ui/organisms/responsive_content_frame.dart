import 'package:flutter/material.dart';
import 'package:responsive_framework/responsive_framework.dart';

class ResponsiveContentFrame extends StatelessWidget {
  const ResponsiveContentFrame({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    final wide = ResponsiveBreakpoints.of(context).largerThan(MOBILE);
    return SafeArea(
      child: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 680),
          child: Padding(
            padding: EdgeInsets.fromLTRB(wide ? 24 : 12, 4, wide ? 24 : 12, 10),
            child: child,
          ),
        ),
      ),
    );
  }
}
