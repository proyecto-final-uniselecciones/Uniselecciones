import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';
import 'package:qr_flutter/qr_flutter.dart';

abstract final class TrainingCheckInQr {
  static const _scheme = 'uniselecciones';
  static const _host = 'checkin';

  static String payloadFor(int trainingId) {
    if (trainingId <= 0) {
      throw ArgumentError.value(trainingId, 'trainingId', 'Debe ser positivo.');
    }
    return Uri(
      scheme: _scheme,
      host: _host,
      pathSegments: ['training', '$trainingId'],
    ).toString();
  }

  static int? trainingIdFrom(String? rawValue) {
    if (rawValue == null) return null;
    final uri = Uri.tryParse(rawValue.trim());
    if (uri == null ||
        uri.scheme != _scheme ||
        uri.host != _host ||
        uri.hasQuery ||
        uri.hasFragment) {
      return null;
    }

    final segments = uri.pathSegments;
    if (segments.length != 2 || segments.first != 'training') return null;
    final trainingId = int.tryParse(segments.last);
    return trainingId != null && trainingId > 0 ? trainingId : null;
  }
}

class TrainingCheckInQrDialog extends StatelessWidget {
  const TrainingCheckInQrDialog({
    required this.trainingId,
    required this.trainingTitle,
    required this.trainingDetails,
    super.key,
  });

  final int trainingId;
  final String trainingTitle;
  final String trainingDetails;

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('QR para registrar asistencia'),
    content: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(trainingTitle, textAlign: TextAlign.center),
          const SizedBox(height: 4),
          Text(
            trainingDetails,
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 18),
          Container(
            padding: const EdgeInsets.all(8),
            color: Colors.white,
            child: SizedBox.square(
              dimension: 240,
              child: QrImageView(
                key: ValueKey('checkin-qr-$trainingId'),
                data: TrainingCheckInQr.payloadFor(trainingId),
                size: 240,
                backgroundColor: Colors.white,
                semanticsLabel: 'Código QR de asistencia a $trainingTitle',
              ),
            ),
          ),
          const SizedBox(height: 12),
          const Text(
            'El jugador puede escanearlo desde su panel. El check-in está '
            'disponible desde 30 minutos antes y durante el entrenamiento.',
            textAlign: TextAlign.center,
          ),
        ],
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.of(context).pop(),
        child: const Text('Cerrar'),
      ),
    ],
  );
}

typedef CheckInQrCameraBuilder = Widget Function(
  BuildContext context,
  ValueChanged<String?> onCodeDetected,
  Widget Function(String message) fallbackBuilder,
);

String checkInScannerErrorMessage(MobileScannerException error) =>
    switch (error.errorCode) {
      MobileScannerErrorCode.permissionDenied =>
        'No se concedió permiso para usar la cámara. Puedes volver y registrar '
            'la asistencia desde el entrenamiento.',
      MobileScannerErrorCode.unsupported =>
        'Este dispositivo no tiene una cámara compatible. Puedes volver y '
            'registrar la asistencia desde el entrenamiento.',
      _ =>
        'No se pudo iniciar la cámara. Puedes volver y registrar la '
            'asistencia desde el entrenamiento.',
    };

class CheckInQrScannerPage extends StatefulWidget {
  const CheckInQrScannerPage({this.cameraBuilder, super.key});

  @visibleForTesting
  final CheckInQrCameraBuilder? cameraBuilder;

  @override
  State<CheckInQrScannerPage> createState() => _CheckInQrScannerPageState();
}

class _CheckInQrScannerPageState extends State<CheckInQrScannerPage> {
  late final MobileScannerController _controller;
  bool _isCompleting = false;
  String? _scanError;

  @override
  void initState() {
    super.initState();
    _controller = MobileScannerController(
      formats: const [BarcodeFormat.qrCode],
      detectionSpeed: DetectionSpeed.noDuplicates,
    );
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Escanear QR de asistencia')),
    body: SafeArea(
      child: Column(
        children: [
          Expanded(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(20),
                child: widget.cameraBuilder == null
                    ? _mobileScanner(context)
                    : widget.cameraBuilder!(
                        context,
                        _onCodeDetected,
                        _fallbackPanel,
                      ),
              ),
            ),
          ),
          if (_scanError != null)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Text(
                _scanError!,
                key: const ValueKey('checkin-qr-invalid'),
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodyMedium
                    ?.copyWith(color: Theme.of(context).colorScheme.error),
              ),
            ),
        ],
      ),
    ),
  );

  Widget _mobileScanner(BuildContext context) => MobileScanner(
    controller: _controller,
    onDetect: (capture) {
      String? rawValue;
      for (final barcode in capture.barcodes) {
        if (barcode.rawValue != null) {
          rawValue = barcode.rawValue;
          break;
        }
      }
      _onCodeDetected(rawValue);
    },
    errorBuilder: (context, error) =>
        _fallbackPanel(checkInScannerErrorMessage(error)),
  );

  Widget _fallbackPanel(String message) => CheckInScannerFallbackPanel(
    message: message,
    onManualCheckIn: _returnToManualCheckIn,
  );

  void _onCodeDetected(String? rawValue) {
    if (_isCompleting) return;
    final trainingId = TrainingCheckInQr.trainingIdFrom(rawValue);
    if (trainingId == null) {
      setState(() {
        _scanError =
            'El código no corresponde a un entrenamiento de '
            'UniSelecciones. Intenta escanearlo de nuevo.';
      });
      return;
    }

    _isCompleting = true;
    _finishWithTraining(trainingId);
  }

  Future<void> _finishWithTraining(int trainingId) async {
    try {
      await _controller.stop();
    } on Object {
      // El lector de prueba puede no tener una cámara nativa conectada.
    }
    if (mounted) Navigator.of(context).pop<int>(trainingId);
  }

  void _returnToManualCheckIn() {
    Navigator.of(context).pop<int>();
  }
}

class CheckInScannerFallbackPanel extends StatelessWidget {
  const CheckInScannerFallbackPanel({
    required this.message,
    required this.onManualCheckIn,
    super.key,
  });

  final String message;
  final VoidCallback onManualCheckIn;

  @override
  Widget build(BuildContext context) => ColoredBox(
    color: Theme.of(context).colorScheme.surface,
    child: Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.no_photography_outlined,
              size: 44,
              color: Theme.of(context).colorScheme.error,
            ),
            const SizedBox(height: 12),
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: onManualCheckIn,
              icon: const Icon(Icons.how_to_reg_outlined),
              label: const Text('Volver al registro manual'),
            ),
          ],
        ),
      ),
    ),
  );
}
