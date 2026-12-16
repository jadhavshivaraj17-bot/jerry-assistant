import 'package:flutter/material.dart';

/// JARVIS HUD palette. Near-black field, cyan and electric blue light.
class JerryHud {
  static const voidColor = Color(0xFF05070C);
  static const panel = Color(0xFF0B1218);
  static const line = Color(0xFF1C3D4E);
  static const cyan = Color(0xFF3DF0FF);
  static const blue = Color(0xFF2F7BFF);
  static const text = Color(0xFFE7F6FF);
  static const mute = Color(0xFF7F97A8);
}

final jerryHudTheme = jerryTheme(Brightness.dark);

ThemeData jerryTheme(Brightness brightness) {
  final dark = brightness == Brightness.dark;
  final scheme = ColorScheme.fromSeed(
    seedColor: dark ? JerryHud.cyan : const Color(0xFF0E7490),
    brightness: brightness,
  );
  final surface = dark ? JerryHud.voidColor : const Color(0xFFF3F7F8);
  final panel = dark ? JerryHud.panel : const Color(0xFFFFFFFF);
  return ThemeData(
    useMaterial3: true,
    brightness: brightness,
    colorScheme: scheme.copyWith(
      surface: surface,
      primary: dark ? JerryHud.cyan : const Color(0xFF0E7490),
      onPrimary: const Color(0xFF041016),
      secondary: JerryHud.blue,
    ),
    scaffoldBackgroundColor: surface,
    appBarTheme: AppBarTheme(
      backgroundColor: surface,
      foregroundColor: dark ? JerryHud.cyan : const Color(0xFF0E3A4A),
      elevation: 0,
      scrolledUnderElevation: 0,
      titleTextStyle: TextStyle(
        fontFamily: 'monospace',
        fontSize: 16,
        letterSpacing: 2.4,
        fontWeight: FontWeight.w600,
        color: dark ? JerryHud.cyan : const Color(0xFF0E3A4A),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: panel,
      indicatorColor: scheme.primary.withValues(alpha: 0.2),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(48, 48),
        backgroundColor: dark ? JerryHud.cyan : const Color(0xFF0E7490),
        foregroundColor: const Color(0xFF041016),
        textStyle: const TextStyle(
          fontFamily: 'monospace',
          letterSpacing: 0.6,
          fontWeight: FontWeight.w700,
        ),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(48, 48),
        foregroundColor: dark ? JerryHud.cyan : const Color(0xFF0E7490),
        side: BorderSide(color: dark ? JerryHud.line : const Color(0xFFB7D4DC)),
        textStyle: const TextStyle(fontFamily: 'monospace', letterSpacing: 0.4),
      ),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(
        minimumSize: const Size(48, 48),
        foregroundColor: dark ? JerryHud.cyan : const Color(0xFF0E7490),
      ),
    ),
    dialogTheme: DialogThemeData(
      backgroundColor: panel,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: BorderSide(
          color: dark
              ? JerryHud.cyan.withValues(alpha: 0.45)
              : const Color(0xFFB7D4DC),
        ),
      ),
    ),
    cardTheme: CardThemeData(
      color: panel,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: BorderSide(color: dark ? JerryHud.line : const Color(0xFFD5E4E8)),
      ),
    ),
    textTheme: TextTheme(
      bodyLarge: TextStyle(
        color: dark ? JerryHud.text : const Color(0xFF102028),
        height: 1.35,
        fontFamily: 'monospace',
      ),
      bodyMedium: TextStyle(
        color: dark ? JerryHud.mute : const Color(0xFF3D5560),
        fontFamily: 'monospace',
      ),
      titleMedium: TextStyle(
        color: dark ? JerryHud.text : const Color(0xFF102028),
        fontFamily: 'monospace',
      ),
      titleLarge: TextStyle(
        color: dark ? JerryHud.cyan : const Color(0xFF0E3A4A),
        fontFamily: 'monospace',
        letterSpacing: 3,
        fontWeight: FontWeight.w700,
      ),
      headlineSmall: TextStyle(
        color: dark ? JerryHud.text : const Color(0xFF102028),
        fontFamily: 'monospace',
      ),
    ),
  );
}
