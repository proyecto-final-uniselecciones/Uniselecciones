import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';
import 'package:uniselecciones/app/auth_controller.dart';
import 'package:uniselecciones/app/theme.dart';
import 'package:uniselecciones/features/auth/presentation/login_screen.dart';

void main() {
  testWidgets('valida el formulario y muestra errores de autenticación', (
    tester,
  ) async {
    final loginRequests = <http.Request>[];
    final auth = AuthController(
      client: MockClient((request) async {
        if (request.url.path == '/health') {
          return _json({'status': 'ok', 'database': 'connected'});
        }
        if (request.url.path == '/auth/login') {
          loginRequests.add(request);
          return _json({'detail': 'Credenciales inválidas.'}, statusCode: 401);
        }
        return http.Response('{}', 404);
      }),
    );
    addTearDown(auth.dispose);

    await tester.pumpWidget(
      ChangeNotifierProvider.value(
        value: auth,
        child: MaterialApp(theme: AppTheme.light, home: const LoginScreen()),
      ),
    );
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('ENTRAR'));
    await tester.tap(find.text('ENTRAR'));
    await tester.pumpAndSettle();
    expect(find.text('Escribe tu correo institucional.'), findsOneWidget);
    expect(find.text('Escribe tu contraseña.'), findsOneWidget);
    expect(loginRequests, isEmpty);

    await tester.enterText(find.byType(TextFormField).at(0), 'no-es-correo');
    await tester.enterText(find.byType(TextFormField).at(1), 'clave-de-prueba');
    await tester.ensureVisible(find.text('ENTRAR'));
    await tester.tap(find.text('ENTRAR'));
    await tester.pumpAndSettle();

    expect(find.text('Revisa el formato del correo.'), findsOneWidget);
    expect(loginRequests, isEmpty);

    await tester.enterText(
      find.byType(TextFormField).at(0),
      'jugadora@example.test',
    );
    await tester.ensureVisible(find.text('ENTRAR'));
    await tester.tap(find.text('ENTRAR'));
    await tester.pumpAndSettle();

    expect(loginRequests, hasLength(1));
    expect(loginRequests.single.method, 'POST');
    expect(jsonDecode(loginRequests.single.body), {
      'email': 'jugadora@example.test',
      'password': 'clave-de-prueba',
    });
    expect(find.text('Correo o contraseña incorrectos.'), findsOneWidget);
    expect(auth.isAuthenticated, isFalse);
  });
}

http.Response _json(Map<String, dynamic> value, {int statusCode = 200}) =>
    http.Response(
      jsonEncode(value),
      statusCode,
      headers: const {'content-type': 'application/json'},
    );
