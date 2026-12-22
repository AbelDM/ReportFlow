import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/reportflow_models.dart';
import '../services/local_store.dart';
import 'activity_form_screen.dart';
import 'sync_screen.dart';

class HomeScreen extends StatefulWidget {
  final VaultSnapshot snapshot;
  final String password;
  final VoidCallback onToggleTheme;
  final VoidCallback onLock;

  const HomeScreen({
    super.key,
    required this.snapshot,
    required this.password,
    required this.onToggleTheme,
    required this.onLock,
  });

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _store = LocalVaultStore();
  final _searchCtrl = TextEditingController();
  String? _filterFolder;
  String? _filterProject;

  List<ActivityItem> get _filtered {
    final q = _searchCtrl.text.trim().toLowerCase();
    return widget.snapshot.activities.where((a) {
      if (_filterFolder != null && a.folderName != _filterFolder) return false;
      if (_filterProject != null && a.projectName != _filterProject) return false;
      if (q.isNotEmpty) {
        final hay = '${a.title} ${a.indicator} ${a.notes} ${a.projectName} ${a.categoryName}'.toLowerCase();
        if (!hay.contains(q)) return false;
      }
      return true;
    }).toList();
  }

  Future<void> _persist() async {
    await _store.saveLocal(widget.snapshot, widget.password);
    if (mounted) setState(() {});
  }

  Future<void> _createFolder() async {
    final ctrl = TextEditingController();
    final name = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Nueva Carpeta'),
        content: TextField(controller: ctrl, decoration: const InputDecoration(hintText: 'Ej. 2026 - Comunicaciones')),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cancelar')),
          FilledButton(onPressed: () => Navigator.pop(ctx, ctrl.text.trim()), child: const Text('Crear')),
        ],
      ),
    );
    if (name == null || name.isEmpty) return;
    if (!widget.snapshot.folders.any((f) => f.name.toLowerCase() == name.toLowerCase())) {
      widget.snapshot.folders.add(FolderItem(name: name));
      await _persist();
    }
  }

  Future<void> _createProject() async {
    if (widget.snapshot.folders.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Crea una carpeta primero.')));
      return;
    }
    String selectedFolder = _filterFolder ?? widget.snapshot.folders.first.name;
    final nameCtrl = TextEditingController();
    final slugCtrl = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setD) => AlertDialog(
          title: const Text('Nuevo Proyecto'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: selectedFolder,
                items: widget.snapshot.folders
                    .map((f) => DropdownMenuItem(value: f.name, child: Text(f.name)))
                    .toList(),
                onChanged: (v) => setD(() => selectedFolder = v ?? selectedFolder),
                decoration: const InputDecoration(labelText: 'Carpeta'),
              ),
              const SizedBox(height: 10),
              TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: 'Nombre del proyecto')),
              const SizedBox(height: 10),
              TextField(controller: slugCtrl, decoration: const InputDecoration(labelText: 'Abreviatura / Slug')),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancelar')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Crear')),
          ],
        ),
      ),
    );
    if (ok == true && nameCtrl.text.trim().isNotEmpty) {
      widget.snapshot.projects.add(ProjectItem(
        folderName: selectedFolder,
        name: nameCtrl.text.trim(),
        slug: slugCtrl.text.trim().toUpperCase(),
      ));
      await _persist();
    }
  }

  Future<void> _openForm({ActivityItem? existing, int? index, bool isDuplicate = false}) async {
    if (widget.snapshot.projects.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Crea primero una carpeta y un proyecto desde el menú lateral.')),
      );
      return;
    }
    final result = await Navigator.of(context).push<ActivityItem>(
      MaterialPageRoute(
        builder: (_) => ActivityFormScreen(
          snapshot: widget.snapshot,
          existing: existing,
          isDuplicate: isDuplicate,
        ),
      ),
    );
    if (result == null) return;
    if (index != null && !isDuplicate) {
      widget.snapshot.activities[index] = result;
    } else {
      widget.snapshot.activities.insert(0, result);
    }
    widget.snapshot.activities.sort((a, b) => b.activityDate.compareTo(a.activityDate));
    await _persist();
  }

  Future<void> _openLink(String url) async {
    final uri = Uri.tryParse(url.startsWith('http') ? url : 'https://$url');
    if (uri != null) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }

  void _showAuthorDialog() {
    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Autor de ReportFlow'),
        content: const Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Abel Daza', style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold)),
            SizedBox(height: 6),
            Text('Teléfono / WhatsApp: +51 994447715'),
            SizedBox(height: 6),
            Text('Versión móvil: v1.3.0 (AES-256 Sync)'),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => _openLink('https://wa.me/51994447715'),
            child: const Text('WhatsApp'),
          ),
          FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cerrar')),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final list = _filtered;
    final projCount = list.map((a) => a.projectName).toSet().length;

    return Scaffold(
      appBar: AppBar(
        title: Text(_filterProject ?? _filterFolder ?? 'ReportFlow'),
        actions: [
          IconButton(
            tooltip: 'Sincronizar bóveda',
            icon: const Icon(Icons.sync),
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute(
                builder: (_) => SyncScreen(
                  snapshot: widget.snapshot,
                  password: widget.password,
                  onMerged: () => setState(() {}),
                ),
              ),
            ),
          ),
          IconButton(tooltip: 'Tema Claro/Oscuro', icon: const Icon(Icons.brightness_6), onPressed: widget.onToggleTheme),
          IconButton(tooltip: 'Bloquear bóveda', icon: const Icon(Icons.lock_outline), onPressed: widget.onLock),
        ],
      ),
      drawer: Drawer(
        child: ListView(
          padding: EdgeInsets.zero,
          children: [
            const DrawerHeader(
              decoration: BoxDecoration(color: Color(0xFF1E3A5F)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  Text('ReportFlow Mobile', style: TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.bold)),
                  SizedBox(height: 4),
                  Text('v1.3.0 · Bóveda cifrada AES-256', style: TextStyle(color: Color(0xFFBAE6FD), fontSize: 12)),
                ],
              ),
            ),
            ListTile(
              leading: const Icon(Icons.list_alt),
              title: Text('Todas las actividades (${widget.snapshot.activities.length})'),
              selected: _filterFolder == null && _filterProject == null,
              onTap: () {
                setState(() {
                  _filterFolder = null;
                  _filterProject = null;
                });
                Navigator.pop(context);
              },
            ),
            const Divider(),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
              child: Row(
                children: [
                  Expanded(child: OutlinedButton(onPressed: _createFolder, child: const Text('+ Carpeta'))),
                  const SizedBox(width: 8),
                  Expanded(child: OutlinedButton(onPressed: _createProject, child: const Text('+ Proyecto'))),
                ],
              ),
            ),
            ...widget.snapshot.folders.map((f) {
              final projs = widget.snapshot.projects.where((p) => p.folderName == f.name).toList();
              return ExpansionTile(
                leading: const Icon(Icons.folder_outlined),
                title: Text(f.name),
                children: projs
                    .map((p) => ListTile(
                          contentPadding: const EdgeInsets.only(left: 44, right: 16),
                          title: Text(p.name),
                          selected: _filterProject == p.name,
                          onTap: () {
                            setState(() {
                              _filterFolder = f.name;
                              _filterProject = p.name;
                            });
                            Navigator.pop(context);
                          },
                        ))
                    .toList(),
              );
            }),
            const Divider(),
            ListTile(
              leading: const Icon(Icons.sync_lock),
              title: const Text('Sincronizar con Desktop'),
              onTap: () {
                Navigator.pop(context);
                Navigator.of(context).push(
                  MaterialPageRoute(
                    builder: (_) => SyncScreen(
                      snapshot: widget.snapshot,
                      password: widget.password,
                      onMerged: () => setState(() {}),
                    ),
                  ),
                );
              },
            ),
            ListTile(
              leading: const Icon(Icons.person_outline),
              title: const Text('Autor del programa'),
              onTap: () {
                Navigator.pop(context);
                _showAuthorDialog();
              },
            ),
          ],
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => _openForm(),
        icon: const Icon(Icons.add),
        label: const Text('Actividad'),
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
            child: TextField(
              controller: _searchCtrl,
              decoration: InputDecoration(
                hintText: 'Buscar por título, indicador u observaciones...',
                prefixIcon: const Icon(Icons.search),
                suffixIcon: _searchCtrl.text.isNotEmpty
                    ? IconButton(
                        icon: const Icon(Icons.clear),
                        onPressed: () {
                          _searchCtrl.clear();
                          setState(() {});
                        },
                      )
                    : null,
                border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                isDense: true,
              ),
              onChanged: (_) => setState(() {}),
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
            child: Row(
              children: [
                Expanded(
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Actividades', style: TextStyle(fontSize: 11, color: Colors.grey)),
                          Text('${list.length}', style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
                        ],
                      ),
                    ),
                  ),
                ),
                Expanded(
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const Text('Proyectos', style: TextStyle(fontSize: 11, color: Colors.grey)),
                          Text('$projCount', style: const TextStyle(fontSize: 20, fontWeight: FontWeight.bold)),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: list.isEmpty
                ? const Center(
                    child: Padding(
                      padding: EdgeInsets.all(24),
                      child: Text(
                        'No hay actividades en esta vista.\nPulsa «+ Actividad» o sincroniza tu bóveda desde ReportFlow Desktop.',
                        textAlign: TextAlign.center,
                      ),
                    ),
                  )
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 84),
                    itemCount: list.length,
                    itemBuilder: (ctx, idx) {
                      final act = list[idx];
                      final realIndex = widget.snapshot.activities.indexOf(act);
                      return Card(
                        margin: const EdgeInsets.only(bottom: 8),
                        child: Padding(
                          padding: const EdgeInsets.all(12),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Chip(
                                    label: Text(act.activityDate, style: const TextStyle(fontSize: 11)),
                                    visualDensity: VisualDensity.compact,
                                  ),
                                  const SizedBox(width: 6),
                                  Expanded(
                                    child: Text(
                                      act.categoryName,
                                      style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Color(0xFF0284C7)),
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                                  PopupMenuButton<String>(
                                    onSelected: (v) async {
                                      if (v == 'edit') {
                                        await _openForm(existing: act, index: realIndex);
                                      } else if (v == 'dup') {
                                        await _openForm(existing: act, isDuplicate: true);
                                      } else if (v == 'del') {
                                        widget.snapshot.activities.removeAt(realIndex);
                                        await _persist();
                                      }
                                    },
                                    itemBuilder: (_) => const [
                                      PopupMenuItem(value: 'edit', child: Text('Editar')),
                                      PopupMenuItem(value: 'dup', child: Text('Duplicar')),
                                      PopupMenuItem(value: 'del', child: Text('Eliminar')),
                                    ],
                                  ),
                                ],
                              ),
                              Text(act.title, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.bold)),
                              const SizedBox(height: 2),
                              Text('${act.projectName} · ${act.folderName}', style: const TextStyle(fontSize: 12, color: Colors.grey)),
                              if (act.indicator.isNotEmpty) ...[
                                const SizedBox(height: 4),
                                Text('Indicador: ${act.indicator}', style: const TextStyle(fontSize: 12)),
                              ],
                              if (act.evidences.isNotEmpty) ...[
                                const SizedBox(height: 8),
                                Wrap(
                                  spacing: 6,
                                  runSpacing: 4,
                                  children: act.evidences
                                      .map((ev) => ActionChip(
                                            avatar: const Icon(Icons.open_in_new, size: 14),
                                            label: Text(ev.platform == 'Otro' ? 'Abrir' : '${ev.platform} (Abrir)', style: const TextStyle(fontSize: 11)),
                                            onPressed: () => _openLink(ev.url),
                                          ))
                                      .toList(),
                                ),
                              ],
                            ],
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}
