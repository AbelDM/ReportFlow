import 'package:flutter/material.dart';

import '../models/reportflow_models.dart';
import '../services/local_store.dart';
import '../services/vault_crypto.dart';

class LockScreen extends StatefulWidget {
  final bool hasExistingVault;
  final void Function(VaultSnapshot snapshot, String password) onUnlocked;

  const LockScreen({
    super.key,
    required this.hasExistingVault,
    required this.onUnlocked,
  });

  @override
  State<LockScreen> createState() => _LockScreenState();
}

class _LockScreenState extends State<LockScreen> {
  final _passCtrl = TextEditingController();
  final _confirmCtrl = TextEditingController();
  final _store = LocalVaultStore();
  bool _loading = false;
  bool _obscure = true;
  String? _error;

  Future<void> _submit() async {
    final pass = _passCtrl.text;
    if (pass.length < 4) {
      setState(() => _error = 'Ingresa un PIN o contraseña de al menos 4 caracteres.');
      return;
    }
    if (!widget.hasExistingVault && pass != _confirmCtrl.text) {
      setState(() => _error = 'Las contraseñas no coinciden.');
      return;
    }

    setState(() {
      _loading = true;
      _error = null;
    });

    try {
      VaultSnapshot snap;
      if (widget.hasExistingVault) {
        snap = await _store.loadLocal(pass);
      } else {
        snap = VaultSnapshot();
        await _store.saveLocal(snap, pass);
      }
      if (!mounted) return;
      widget.onUnlocked(snap, pass);
    } on VaultSecurityException catch (e) {
      setState(() => _error = e.message);
    } catch (e) {
      setState(() => _error = 'Error al abrir la bóveda: $e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 400),
            child: Card(
              elevation: 2,
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Container(
                      width: 68,
                      height: 68,
                      decoration: BoxDecoration(
                        color: const Color(0xFF1E3A5F),
                        borderRadius: BorderRadius.circular(18),
                      ),
                      child: const Icon(Icons.verified_user_rounded, color: Color(0xFF38BDF8), size: 36),
                    ),
                    const SizedBox(height: 16),
                    const Text(
                      'ReportFlow Mobile',
                      style: TextStyle(fontSize: 22, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      widget.hasExistingVault
                          ? 'Ingresa tu contraseña o PIN para desbloquear tu bóveda cifrada AES-256.'
                          : 'Crea una contraseña o PIN (usa la misma que en ReportFlow Desktop para sincronizar).',
                      textAlign: TextAlign.center,
                      style: TextStyle(fontSize: 13, color: cs.onSurfaceVariant),
                    ),
                    const SizedBox(height: 20),
                    TextField(
                      controller: _passCtrl,
                      obscureText: _obscure,
                      decoration: InputDecoration(
                        labelText: 'Contraseña / PIN',
                        border: const OutlineInputBorder(),
                        prefixIcon: const Icon(Icons.lock_outline),
                        suffixIcon: IconButton(
                          icon: Icon(_obscure ? Icons.visibility : Icons.visibility_off),
                          onPressed: () => setState(() => _obscure = !_obscure),
                        ),
                      ),
                      onSubmitted: (_) => widget.hasExistingVault ? _submit() : null,
                    ),
                    if (!widget.hasExistingVault) ...[
                      const SizedBox(height: 12),
                      TextField(
                        controller: _confirmCtrl,
                        obscureText: _obscure,
                        decoration: const InputDecoration(
                          labelText: 'Confirmar contraseña / PIN',
                          border: OutlineInputBorder(),
                          prefixIcon: Icon(Icons.lock_reset),
                        ),
                        onSubmitted: (_) => _submit(),
                      ),
                    ],
                    if (_error != null) ...[
                      const SizedBox(height: 12),
                      Text(_error!, style: TextStyle(color: cs.error, fontSize: 13)),
                    ],
                    const SizedBox(height: 20),
                    SizedBox(
                      width: double.infinity,
                      height: 46,
                      child: FilledButton(
                        onPressed: _loading ? null : _submit,
                        child: _loading
                            ? const SizedBox(
                                width: 20,
                                height: 20,
                                child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                              )
                            : Text(widget.hasExistingVault ? 'Desbloquear' : 'Crear bóveda segura'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
