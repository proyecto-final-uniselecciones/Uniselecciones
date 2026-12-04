import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter/foundation.dart';
import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'app/auth_controller.dart';
import 'app/offline_store.dart';
import 'app/session_store.dart';
import 'app/uniselecciones_app.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final auth = AuthController(
    offlineStore: kIsWeb ? null : OfflineStore(),
    sessionStore: kIsWeb ? null : SecureSessionStore(),
    connectivityChanges: kIsWeb
        ? null
        : Connectivity().onConnectivityChanged.map(
            (results) =>
                results.any((result) => result != ConnectivityResult.none),
          ),
  );
  await auth.restoreSession();

  runApp(
    ChangeNotifierProvider.value(value: auth, child: const UniSeleccionesApp()),
  );
}
