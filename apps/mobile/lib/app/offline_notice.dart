import 'package:material_ui/material_ui.dart';

import 'theme.dart';

class OfflineNotice extends StatelessWidget {
  const OfflineNotice({super.key});

  @override
  Widget build(BuildContext context) => Container(
    key: const ValueKey('offline-cache-notice'),
    margin: const EdgeInsets.only(bottom: 16),
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: UniColors.gold.withValues(alpha: 0.12),
      border: Border.all(color: UniColors.gold.withValues(alpha: 0.45)),
      borderRadius: BorderRadius.circular(14),
    ),
    child: const Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(Icons.wifi_off_outlined, color: Color(0xFF765500)),
        SizedBox(width: 10),
        Expanded(
          child: Text(
            'Sin conexión: se muestran datos deportivos guardados en este '
            'dispositivo. Los datos médicos no se guardan sin conexión y los '
            'check-ins pendientes se enviarán al recuperar la red.',
          ),
        ),
      ],
    ),
  );
}
