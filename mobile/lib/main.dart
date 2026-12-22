import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'models/reportflow_models.dart';
import 'screens/home_screen.dart';
import 'screens/lock_screen.dart';
import 'services/local_store.dart';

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
  final _store = LocalVaultStore();
  ThemeMode _themeMode = ThemeMode.light;
  bool _checked = false;
  bool _hasVault = false;
  VaultSnapshot? _snapshot;
  String? _password;

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    final prefs = await SharedPreferences.getInstance();
    final isDark = prefs.getBool('dark_mode') ?? false;
    final hasVault = await _store.hasLocalVault();
    if (!mounted) return;
    setState(() {
      _themeMode = isDark ? ThemeMode.dark : ThemeMode.light;
      _hasVault = hasVault;
      _checked = true;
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
      home: !_checked
          ? const Scaffold(body: Center(child: CircularProgressIndicator()))
          : (_snapshot == null || _password == null)
              ? LockScreen(
                  hasExistingVault: _hasVault,
                  onUnlocked: (snap, pass) {
                    setState(() {
                      _snapshot = snap;
                      _password = pass;
                      _hasVault = true;
                    });
                  },
                )
              : HomeScreen(
                  snapshot: _snapshot!,
                  password: _password!,
                  onToggleTheme: _toggleTheme,
                  onLock: () {
                    setState(() {
                      _snapshot = null;
                      _password = null;
                    });
                  },
                ),
    );
  }
}
