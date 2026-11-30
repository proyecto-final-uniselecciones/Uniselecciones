import 'package:material_ui/material_ui.dart';

class MatchResultDialog extends StatefulWidget {
  const MatchResultDialog({required this.matches, super.key});

  final List<Map<String, dynamic>> matches;

  @override
  State<MatchResultDialog> createState() => _MatchResultDialogState();
}

class _MatchResultDialogState extends State<MatchResultDialog> {
  final _formKey = GlobalKey<FormState>();
  final _localScore = TextEditingController();
  final _visitorScore = TextEditingController();
  int? _matchId;

  @override
  void initState() {
    super.initState();
    if (widget.matches.isNotEmpty) {
      _matchId = widget.matches.first['id_partido'] as int;
    }
  }

  @override
  void dispose() {
    _localScore.dispose();
    _visitorScore.dispose();
    super.dispose();
  }

  String? _validateScore(String? value) {
    final score = int.tryParse(value?.trim() ?? '');
    if (score == null || score < 0 || score > 999) {
      return 'Ingresa un marcador de 0 a 999.';
    }
    return null;
  }

  void _save() {
    if (!(_formKey.currentState?.validate() ?? false) || _matchId == null) {
      return;
    }
    Navigator.pop(context, {
      'id_partido': _matchId,
      'marcador_local': int.parse(_localScore.text.trim()),
      'marcador_visita': int.parse(_visitorScore.text.trim()),
    });
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Registrar resultado'),
    content: SizedBox(
      width: 500,
      child: Form(
        key: _formKey,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            DropdownButtonFormField<int>(
              initialValue: _matchId,
              decoration: const InputDecoration(
                labelText: 'Partido pendiente',
                prefixIcon: Icon(Icons.sports_basketball),
              ),
              items: widget.matches
                  .map(
                    (match) => DropdownMenuItem<int>(
                      value: match['id_partido'] as int,
                      child: Text(
                        '${match['seleccion_local']} vs '
                        '${match['seleccion_visita']}',
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  )
                  .toList(),
              validator: (value) =>
                  value == null ? 'Selecciona un partido pendiente.' : null,
              onChanged: (value) => setState(() => _matchId = value),
            ),
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: TextFormField(
                    controller: _localScore,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Marcador de tu selección',
                    ),
                    validator: _validateScore,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: TextFormField(
                    controller: _visitorScore,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Marcador del rival',
                    ),
                    validator: _validateScore,
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancelar'),
      ),
      FilledButton(onPressed: _save, child: const Text('Guardar resultado')),
    ],
  );
}
