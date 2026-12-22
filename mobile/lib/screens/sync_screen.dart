import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:share_plus/share_plus.dart';

import '../models/reportflow_models.dart';
import '../services/local_store.dart';
import '../services/vault_crypto.dart';

class SyncScreen extends StatefulWidget {
  final VaultSnapshot snapshot;
  final String password;
  final VoidCallback onMerged;

  const SyncScreen({
    super.key,
    required this.snapshot,
    required this.password,
    required this.onMerged,
  });

  @override
  State<SyncScreen> createState() => _SyncScreenState();
}

class _SyncScreenState extends State<SyncScreen> {
  final _store = LocalVaultStore();
  bool _busy = false;
  String? _status;

  Future<void> _importFromCloud() async {
    setState(() {
      _busy = true;
      _status = null;
    });
    try {
      final result = await FilePicker.platform.pickFiles(type: FileType.any);
      if (result == null || result.files.single.path == null) {
        setState(() => _busy = false);
        return;
      }
      final file = File(result.files.single.path!);
      final raw = await file.readAsString();
      final decoded = await VaultCrypto.decryptPayload(raw, widget.password);
      final incoming = VaultSnapshot.fromJson(decoded);
      final stats = LocalVaultStore.mergeInto(widget.snapshot, incoming);
      await _store.saveLocal(widget.snapshot, widget.password);
      widget.onMerged();
      setState(() {
        _status =
            'Sincronizado correctamente:\n• Carpetas nuevas: ${stats['folders_added']}\n• Proyectos nuevos: ${stats['projects_added']}\n• Actividades nuevas: ${stats['activities_added']}\n• Actividades actualizadas: ${stats['activities_updated']}';
      });
    } on VaultSecurityException catch (e) {
      setState(() => _status = 'Error de seguridad: ${e.message}');
    } catch (e) {
      setState(() => _status = 'No se pudo importar la bóveda: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _exportToCloud() async {
    setState(() {
      _busy = true;
      _status = null;
    });
    try {
      final outFile = await _store.exportShareableVault(widget.snapshot, widget.password);
      await Share.shareXFiles(
        [XFile(outFile.path)],
        subject: 'ReportFlow Sync Vault (AES-256)',
        text: 'Guarda este archivo en tu carpeta ReportFlow_Sync de Google Drive / OneDrive.',
      );
      setState(() => _status = 'Bóveda cifrada lista para guardar en Google Drive / OneDrive.');
    } catch (e) {
      setState(() => _status = 'Error al exportar bóveda: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Sincronización Segura AES-256')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: const [
                  Text(
                    'Cómo sincronizar con ReportFlow Desktop',
                    style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                  ),
                  SizedBox(height: 8),
                  Text(
                    '1. En tu PC (ReportFlow Desktop), ve a Configuración → Nube y Respaldo y pulsa «Sincronizar ahora».\n'
                    '2. El archivo cifrado reportflow_sync.rfvault se guarda en tu Google Drive / OneDrive.\n'
                    '3. Aquí en tu celular, pulsa «Importar bóveda» y elige ese archivo desde Google Drive.\n'
                    '4. Cuando registres actividades en tu celular, pulsa «Exportar bóveda» y guárdalo en ReportFlow_Sync.',
                    style: TextStyle(height: 1.45),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: _busy ? null : _importFromCloud,
            icon: const Icon(Icons.cloud_download_outlined),
            label: const Text('Importar bóveda (.rfvault) desde Google Drive / Nube'),
          ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: _busy ? null : _exportToCloud,
            icon: const Icon(Icons.cloud_upload_outlined),
            label: const Text('Exportar / Compartir bóveda cifrada (.rfvault)'),
          ),
          if (_busy) ...[
            const SizedBox(height: 20),
            const Center(child: CircularProgressIndicator()),
          ],
          if (_status != null) ...[
            const SizedBox(height: 16),
            Card(
              color: Theme.of(context).colorScheme.surfaceContainerHighest,
              child: Padding(
                padding: const EdgeInsets.all(14),
                child: Text(_status!),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
