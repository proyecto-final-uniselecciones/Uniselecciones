import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:qr_flutter/qr_flutter.dart';
import 'package:uniselecciones/features/home/presentation/checkin_qr.dart';

void main() {
  group('TrainingCheckInQr', () {
    test('crea y analiza un payload de entrenamiento', () {
      final payload = TrainingCheckInQr.payloadFor(123);

      expect(payload, 'uniselecciones://checkin/training/123');
      expect(TrainingCheckInQr.trainingIdFrom(payload), 123);
    });

    test('rechaza payloads inválidos o que no sean de check-in', () {
      expect(TrainingCheckInQr.trainingIdFrom(null), isNull);
      expect(TrainingCheckInQr.trainingIdFrom('not-a-qr'), isNull);
      expect(
        TrainingCheckInQr.trainingIdFrom('uniselecciones://checkin/training/0'),
        isNull,
      );
      expect(
        TrainingCheckInQr.trainingIdFrom(
          'uniselecciones://checkin/training/123?player=77',
        ),
        isNull,
      );
      expect(
        TrainingCheckInQr.trainingIdFrom('uniselecciones://other/training/123'),
        isNull,
      );
      expect(() => TrainingCheckInQr.payloadFor(0), throwsArgumentError);
    });
  });

  test(
    'explica el rechazo del permiso de cámara y conserva la alternativa',
    () {
      final message = checkInScannerErrorMessage(
        const MobileScannerException(
          errorCode: MobileScannerErrorCode.permissionDenied,
        ),
      );

      expect(message, contains('No se concedió permiso para usar la cámara.'));
      expect(
        message,
        contains('registrar la asistencia desde el entrenamiento'),
      );
    },
  );

  testWidgets('muestra el QR del entrenamiento seleccionado', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: TrainingCheckInQrDialog(
            trainingId: 123,
            trainingTitle: 'Táctico',
            trainingDetails: '10/12 · Cancha Norte',
          ),
        ),
      ),
    );

    expect(find.byType(QrImageView), findsOneWidget);
    final qr = tester.widget<QrImageView>(
      find.byKey(const ValueKey('checkin-qr-123')),
    );
    expect(qr.semanticsLabel, 'Código QR de asistencia a Táctico');
    expect(find.text('Táctico'), findsOneWidget);
    expect(find.text('QR para registrar asistencia'), findsOneWidget);
  });

  testWidgets('rechaza una lectura QR que no tenga formato UniSelecciones', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: CheckInQrScannerPage(
          cameraBuilder: (context, onCodeDetected, fallbackBuilder) => Center(
            child: FilledButton(
              key: const ValueKey('scan-invalid-qr'),
              onPressed: () => onCodeDetected('https://example.com/123'),
              child: const Text('Simular lectura inválida'),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.byKey(const ValueKey('scan-invalid-qr')));
    await tester.pump();

    expect(find.byKey(const ValueKey('checkin-qr-invalid')), findsOneWidget);
    expect(find.text('Simular lectura inválida'), findsOneWidget);
  });

  testWidgets('permite salir del escáner para volver al registro manual', (
    tester,
  ) async {
    int? selectedTraining;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => Scaffold(
            body: TextButton(
              key: const ValueKey('open-scanner'),
              onPressed: () async {
                selectedTraining = await Navigator.of(context).push<int>(
                  MaterialPageRoute<int>(
                    builder: (_) => CheckInQrScannerPage(
                      cameraBuilder: (
                        context,
                        onCodeDetected,
                        fallbackBuilder,
                      ) => fallbackBuilder('No hay cámara.'),
                    ),
                  ),
                );
              },
              child: const Text('Abrir escáner'),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.byKey(const ValueKey('open-scanner')));
    await tester.pumpAndSettle();
    expect(find.text('No hay cámara.'), findsOneWidget);

    await tester.tap(find.text('Volver al registro manual'));
    await tester.pumpAndSettle();

    expect(selectedTraining, isNull);
    expect(find.text('Abrir escáner'), findsOneWidget);
  });
}
