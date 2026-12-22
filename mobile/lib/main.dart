import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'screens/auth_screen.dart';
import 'screens/home_screen.dart';
import 'services/supabase_cloud_service.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const ReportFlowMobileApp());
}

class ReportFlowMobileApp extends StatefulWidget {
  const ReportFlowMobileApp({super.key});

  @override
  State<ReportFlowMobileApp> createState() => _ReportFlowMobileAppState();
}

class _ReportFlowMobileAppState extends State<ReportFlowMobileApp> {
  final _cloud = SupabaseCloudService();
  ThemeMode _themeMode = ThemeMode.light;
  bool _ready = false;

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    final prefs = await SharedPreferences.getInstance();
    final isDark = prefs.getBool('dark_mode') ?? false;
    await _cloud.loadSession();
    if (!mounted) return;
    setState(() {
      _themeMode = isDark ? ThemeMode.dark : ThemeMode.light;
      _ready = true;
    });
  }

  Future<void> _toggleTheme() async {
    final next = _themeMode == ThemeMode.dark ? ThemeMode.light : ThemeMode.dark;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setBool('dark_mode', next == ThemeMode.dark);
    setState(() => _themeMode = next);
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'ReportFlow',
      debugShowCheckedModeBanner: false,
      themeMode: _themeMode,
      theme: ThemeData(
        useMaterial3: true,
        colorSchemeSeed: const Color(0xFF1E3A5F),
        brightness: Brightness.light,
      ),
      darkTheme: ThemeData(
        useMaterial3: true,
        colorSchemeSeed: const Color(0xFF38BDF8),
        brightness: Brightness.dark,
      ),
      home: !_ready
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : !_cloud.isAuthenticated
              ? AuthScreen(
                  cloud: _cloud,
                  onAuthenticated: () => setState(() {}),
                )
              : HomeScreen(
                  cloud: _cloud,
                  onToggleTheme: _toggleTheme,
                  onSignedOut: () => setState(() {}),
                ),
    );
  }
}
