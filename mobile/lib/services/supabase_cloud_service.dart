import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../models/reportflow_models.dart';
import 'local_store.dart';

const String kSupabaseUrl = 'https://kjnehxnuqqsrlhfrwizn.supabase.co';
const String kSupabasePublishableKey = 'sb_publishable_GnX4z-vgcTNFhrX3GNn_qg_1OgQQT8O';

class CloudException implements Exception {
  final String message;
  CloudException(this.message);
  @override
  String toString() => message;
}

class CloudReportItem {
  final String id;
  final String reportTitle;
  final String projectName;
  final String fileName;
  final String fileFormat;
  final String storagePath;
  final int fileSize;
  final String reportedMonths;
  final String reportYear;
  final String createdAt;

  CloudReportItem({
    required this.id,
    required this.reportTitle,
    required this.projectName,
    required this.fileName,
    required this.fileFormat,
    required this.storagePath,
    required this.fileSize,
    required this.reportedMonths,
    required this.reportYear,
    required this.createdAt,
  });

  factory CloudReportItem.fromJson(Map<String, dynamic> j) => CloudReportItem(
        id: (j['id'] ?? '').toString(),
        reportTitle: (j['report_title'] ?? '').toString(),
        projectName: (j['project_name'] ?? '').toString(),
        fileName: (j['file_name'] ?? 'informe').toString(),
        fileFormat: (j['file_format'] ?? 'pdf').toString().toLowerCase(),
        storagePath: (j['storage_path'] ?? '').toString(),
        fileSize: (j['file_size'] as num?)?.toInt() ?? 0,
        reportedMonths: (j['reported_months'] ?? '').toString(),
        reportYear: (j['report_year'] ?? '').toString(),
        createdAt: (j['created_at'] ?? '').toString(),
      );
}

class SupabaseCloudService {
  String _userId = '';
  String _email = '';
  String _accessToken = '';
  String _refreshToken = '';

  bool get isAuthenticated => _accessToken.isNotEmpty && _userId.isNotEmpty;
  String get userId => _userId;
  String get email => _email;

  Future<void> loadSession() async {
    final prefs = await SharedPreferences.getInstance();
    _userId = prefs.getString('sb_user_id') ?? '';
    _email = prefs.getString('sb_email') ?? '';
    _accessToken = prefs.getString('sb_access_token') ?? '';
    _refreshToken = prefs.getString('sb_refresh_token') ?? '';
  }

  Future<void> _saveSession() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('sb_user_id', _userId);
    await prefs.setString('sb_email', _email);
    await prefs.setString('sb_access_token', _accessToken);
    await prefs.setString('sb_refresh_token', _refreshToken);
  }

  Future<void> _clearSession() async {
    _userId = '';
    _email = '';
    _accessToken = '';
    _refreshToken = '';
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove('sb_user_id');
    await prefs.remove('sb_email');
    await prefs.remove('sb_access_token');
    await prefs.remove('sb_refresh_token');
  }

  Map<String, String> _headers({bool auth = true, Map<String, String>? extra}) {
    final h = <String, String>{
      'apikey': kSupabasePublishableKey,
      'Content-Type': 'application/json',
    };
    if (auth && _accessToken.isNotEmpty) {
      h['Authorization'] = 'Bearer $_accessToken';
    }
    if (extra != null) h.addAll(extra);
    return h;
  }

  String _extractError(http.Response resp, String fallback) {
    try {
      final data = jsonDecode(resp.body);
      if (data is Map) {
        for (final k in ['msg', 'error_description', 'message', 'error']) {
          if (data[k] != null && data[k].toString().isNotEmpty) {
            return data[k].toString();
          }
        }
      }
    } catch (_) {}
    return '$fallback (HTTP ${resp.statusCode})';
  }

  Future<String> signUp(String email, String password) async {
    final clean = email.trim().toLowerCase();
    if (clean.isEmpty || !clean.contains('@')) {
      throw CloudException('Ingresa un correo electrónico válido.');
    }
    if (password.length < 6) {
      throw CloudException('La contraseña debe tener al menos 6 caracteres.');
    }
    final resp = await http
        .post(
          Uri.parse('$kSupabaseUrl/auth/v1/signup'),
          headers: _headers(auth: false),
          body: jsonEncode({'email': clean, 'password': password}),
        )
        .timeout(const Duration(seconds: 15));

    if (resp.statusCode >= 400) {
      throw CloudException(_extractError(resp, 'No se pudo crear la cuenta'));
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    final user = (data['user'] as Map<String, dynamic>?) ?? {};
    final token = (data['access_token'] ?? '').toString();
    if (token.isNotEmpty && (user['id'] ?? '').toString().isNotEmpty) {
      _userId = user['id'].toString();
      _email = (user['email'] ?? clean).toString();
      _accessToken = token;
      _refreshToken = (data['refresh_token'] ?? '').toString();
      await _saveSession();
      return 'OK';
    }
    return 'Cuenta creada. Revisa tu correo para confirmarla y luego inicia sesión.';
  }

  Future<void> signIn(String email, String password) async {
    final clean = email.trim().toLowerCase();
    if (clean.isEmpty || password.isEmpty) {
      throw CloudException('Ingresa tu correo y contraseña.');
    }
    final resp = await http
        .post(
          Uri.parse('$kSupabaseUrl/auth/v1/token?grant_type=password'),
          headers: _headers(auth: false),
          body: jsonEncode({'email': clean, 'password': password}),
        )
        .timeout(const Duration(seconds: 15));

    if (resp.statusCode >= 400) {
      throw CloudException(_extractError(resp, 'Correo o contraseña incorrectos'));
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    final user = (data['user'] as Map<String, dynamic>?) ?? {};
    _userId = (user['id'] ?? '').toString();
    _email = (user['email'] ?? clean).toString();
    _accessToken = (data['access_token'] ?? '').toString();
    _refreshToken = (data['refresh_token'] ?? '').toString();
    if (!isAuthenticated) {
      throw CloudException('No se recibió un token de sesión válido.');
    }
    await _saveSession();
  }

  Future<bool> _refreshTokenNow() async {
    if (_refreshToken.isEmpty) return false;
    final resp = await http
        .post(
          Uri.parse('$kSupabaseUrl/auth/v1/token?grant_type=refresh_token'),
          headers: _headers(auth: false),
          body: jsonEncode({'refresh_token': _refreshToken}),
        )
        .timeout(const Duration(seconds: 15));
    if (resp.statusCode >= 400) return false;
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    final token = (data['access_token'] ?? '').toString();
    if (token.isEmpty) return false;
    _accessToken = token;
    _refreshToken = (data['refresh_token'] ?? _refreshToken).toString();
    await _saveSession();
    return true;
  }

  Future<http.Response> _authedGet(Uri uri, {Map<String, String>? extra}) async {
    var resp = await http.get(uri, headers: _headers(extra: extra)).timeout(const Duration(seconds: 25));
    if (resp.statusCode == 401 && await _refreshTokenNow()) {
      resp = await http.get(uri, headers: _headers(extra: extra)).timeout(const Duration(seconds: 25));
    }
    return resp;
  }

  Future<http.Response> _authedPost(Uri uri, Object? body, {Map<String, String>? extra}) async {
    var resp = await http.post(uri, headers: _headers(extra: extra), body: body).timeout(const Duration(seconds: 25));
    if (resp.statusCode == 401 && await _refreshTokenNow()) {
      resp = await http.post(uri, headers: _headers(extra: extra), body: body).timeout(const Duration(seconds: 25));
    }
    return resp;
  }

  Future<void> signOut() async {
    if (isAuthenticated) {
      try {
        await http
            .post(Uri.parse('$kSupabaseUrl/auth/v1/logout'), headers: _headers())
            .timeout(const Duration(seconds: 8));
      } catch (_) {}
    }
    await _clearSession();
  }

  /// Sincronización bidireccional con Desktop mediante user_snapshots.
  Future<Map<String, int>> syncSnapshot(VaultSnapshot local) async {
    if (!isAuthenticated) {
      throw CloudException('Inicia sesión para sincronizar.');
    }
    final getUri = Uri.parse(
      '$kSupabaseUrl/rest/v1/user_snapshots?user_id=eq.$_userId&select=payload,updated_at',
    );
    final resp = await _authedGet(getUri);
    if (resp.statusCode >= 400) {
      throw CloudException(_extractError(resp, 'Error al consultar la nube'));
    }

    var stats = {'folders_added': 0, 'projects_added': 0, 'activities_added': 0, 'activities_updated': 0};
    final rows = jsonDecode(resp.body) as List;
    if (rows.isNotEmpty && rows.first is Map && rows.first['payload'] is Map) {
      final remote = VaultSnapshot.fromJson(rows.first['payload'] as Map<String, dynamic>);
      stats = LocalVaultStore.mergeInto(local, remote);
    }

    final postUri = Uri.parse('$kSupabaseUrl/rest/v1/user_snapshots');
    final upResp = await _authedPost(
      postUri,
      jsonEncode({
        'user_id': _userId,
        'payload': local.toJson(),
        'device': 'Mobile-Android',
        'updated_at': DateTime.now().toUtc().toIso8601String(),
      }),
      extra: {'Prefer': 'resolution=merge-duplicates,return=minimal'},
    );
    if (upResp.statusCode >= 400) {
      throw CloudException(_extractError(upResp, 'Error al guardar en la nube'));
    }
    return stats;
  }

  /// Lista los informes Word, PDF y Excel generados por el usuario.
  Future<List<CloudReportItem>> listReports() async {
    if (!isAuthenticated) return [];
    final uri = Uri.parse('$kSupabaseUrl/rest/v1/generated_reports?select=*&order=created_at.desc&limit=100');
    final resp = await _authedGet(uri);
    if (resp.statusCode >= 400) {
      throw CloudException(_extractError(resp, 'No se pudo cargar los informes'));
    }
    final list = jsonDecode(resp.body) as List;
    return list.whereType<Map<String, dynamic>>().map(CloudReportItem.fromJson).toList();
  }

  /// Descarga un informe privado del bucket 'reports' a almacenamiento local temporal.
  Future<File> downloadReport(CloudReportItem report) async {
    final encoded = report.storagePath.split('/').map(Uri.encodeComponent).join('/');
    final uri = Uri.parse('$kSupabaseUrl/storage/v1/object/authenticated/reports/$encoded');
    final resp = await _authedGet(uri);
    if (resp.statusCode >= 400) {
      throw CloudException(_extractError(resp, 'No se pudo descargar el informe'));
    }
    final dir = await getTemporaryDirectory();
    final safeName = report.fileName.replaceAll(RegExp(r'[\\/:*?"<>|]'), '_');
    final out = File('${dir.path}/$safeName');
    await out.writeAsBytes(resp.bodyBytes);
    return out;
  }
}
