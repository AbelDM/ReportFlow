import 'dart:convert';
import 'dart:math';
import 'dart:typed_data';

import 'package:cryptography/cryptography.dart';

/// Protocolo AES-256-GCM + PBKDF2-HMAC-SHA256 100 % compatible con ReportFlow Desktop.
class VaultSecurityException implements Exception {
  final String message;
  VaultSecurityException(this.message);
  @override
  String toString() => message;
}

class VaultCrypto {
  static const String magic = 'REPORTFLOW_VAULT';
  static const int formatVersion = 1;
  static const int defaultIterations = 200000;

  static Uint8List _randomBytes(int length) {
    final rng = Random.secure();
    return Uint8List.fromList(List<int>.generate(length, (_) => rng.nextInt(256)));
  }

  static Future<SecretKey> _deriveKey(
    String password,
    List<int> salt, {
    int iterations = defaultIterations,
  }) async {
    if (password.length < 4) {
      throw VaultSecurityException('La contraseña o PIN debe tener al menos 4 caracteres.');
    }
    final pbkdf2 = Pbkdf2(
      macAlgorithm: Hmac.sha256(),
      iterations: iterations,
      bits: 256,
    );
    return pbkdf2.deriveKeyFromPassword(password: password, nonce: salt);
  }

  static Future<String> encryptPayload(Map<String, dynamic> payload, String password) async {
    final salt = _randomBytes(16);
    final nonce = _randomBytes(12);
    final secretKey = await _deriveKey(password, salt);

    final algorithm = AesGcm.with256bits();
    final plaintext = utf8.encode(jsonEncode(payload));
    final aad = utf8.encode('$magic:$formatVersion');

    final box = await algorithm.encrypt(
      plaintext,
      secretKey: secretKey,
      nonce: nonce,
      aad: aad,
    );

    final envelope = <String, dynamic>{
      'magic': magic,
      'format_version': formatVersion,
      'kdf': 'PBKDF2-HMAC-SHA256',
      'iterations': defaultIterations,
      'salt': base64Encode(salt),
      'nonce': base64Encode(nonce),
      'ciphertext': base64Encode(box.cipherText),
      'tag': base64Encode(box.mac.bytes),
      'updated_at': DateTime.now().toIso8601String().substring(0, 19),
      'device': 'Mobile-Android',
    };
    return const JsonEncoder.withIndent('  ').convert(envelope);
  }

  static Future<Map<String, dynamic>> decryptPayload(String rawText, String password) async {
    Map<String, dynamic> envelope;
    try {
      envelope = jsonDecode(rawText) as Map<String, dynamic>;
    } catch (_) {
      throw VaultSecurityException('El archivo de bóveda está dañado o no es válido.');
    }

    if (envelope['magic'] != magic) {
      throw VaultSecurityException('El archivo seleccionado no pertenece a ReportFlow.');
    }

    try {
      final fmtVer = (envelope['format_version'] as num?)?.toInt() ?? 1;
      final iterations = (envelope['iterations'] as num?)?.toInt() ?? defaultIterations;
      final salt = base64Decode(envelope['salt'].toString());
      final nonce = base64Decode(envelope['nonce'].toString());
      final cipherText = base64Decode(envelope['ciphertext'].toString());
      final tag = base64Decode(envelope['tag'].toString());

      final secretKey = await _deriveKey(password, salt, iterations: iterations);
      final algorithm = AesGcm.with256bits();
      final aad = utf8.encode('$magic:$fmtVer');

      final clear = await algorithm.decrypt(
        SecretBox(cipherText, nonce: nonce, mac: Mac(tag)),
        secretKey: secretKey,
        aad: aad,
      );
      return jsonDecode(utf8.decode(clear)) as Map<String, dynamic>;
    } on SecretBoxAuthenticationError {
      throw VaultSecurityException(
        'Contraseña/PIN incorrecta o el archivo fue manipulado externamente.',
      );
    } on VaultSecurityException {
      rethrow;
    } catch (_) {
      throw VaultSecurityException('No se pudo descifrar la bóveda. Verifica tu contraseña.');
    }
  }
}
