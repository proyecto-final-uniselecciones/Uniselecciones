import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// Guarda únicamente la sesión activa en el almacén seguro del sistema.
/// Las contraseñas nunca se conservan.
abstract interface class SessionStore {
  Future<void> save({
    required String token,
    required Map<String, dynamic> user,
  });
  Future<StoredSession?> read();
  Future<void> clear();
}

class SecureSessionStore implements SessionStore {
  SecureSessionStore({FlutterSecureStorage? storage})
    : _storage = storage ?? const FlutterSecureStorage();

  static const _sessionKey = 'uniselecciones.auth.session.v1';
  final FlutterSecureStorage _storage;

  @override
  Future<void> save({
    required String token,
    required Map<String, dynamic> user,
  }) => _storage.write(
    key: _sessionKey,
    value: jsonEncode({'access_token': token, 'user': user}),
  );

  @override
  Future<StoredSession?> read() async {
    final value = await _storage.read(key: _sessionKey);
    if (value == null) return null;
    try {
      final decoded = jsonDecode(value);
      if (decoded is! Map<String, dynamic>) return null;
      final token = decoded['access_token'];
      final user = decoded['user'];
      if (token is! String || token.isEmpty || user is! Map<String, dynamic>) {
        return null;
      }
      return StoredSession(token: token, user: user);
    } on FormatException {
      await clear();
      return null;
    }
  }

  @override
  Future<void> clear() => _storage.delete(key: _sessionKey);
}

class StoredSession {
  const StoredSession({required this.token, required this.user});

  final String token;
  final Map<String, dynamic> user;
}
