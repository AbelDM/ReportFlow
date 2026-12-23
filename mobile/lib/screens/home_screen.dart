import 'package:flutter/material.dart';
import 'package:open_filex/open_filex.dart';
import 'package:share_plus/share_plus.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/reportflow_models.dart';
import '../services/local_store.dart';
import '../services/supabase_cloud_service.dart';
import 'activity_form_screen.dart';

class HomeScreen extends StatefulWidget {
  final SupabaseCloudService cloud;
  final VoidCallback onToggleTheme;
  final VoidCallback onSignedOut;

  const HomeScreen({
    super.key,
    required this.cloud,
    required this.onToggleTheme,
    required this.onSignedOut,
  });

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _store = LocalVaultStore();
  final _searchCtrl = TextEditingController();
  VaultSnapshot _snapshot = VaultSnapshot();
  List<CloudReportItem> _reports = [];

  int _tabIndex = 0; // 0 = Actividades, 1 = Informes en la nube
  bool _syncing = false;
  String? _filterFolder;
  String? _filterProject;

  String get _localKey => 'rf_${widget.cloud.userId}';

  @override
  void initState() {
    super.initState();
    _bootstrap();
  }

  Future<void> _bootstrap() async {
    try {
      _snapshot = await _store.loadLocal(_localKey);
      if (mounted) setState(() {});
    } catch (_) {}
    await _syncAll(silent: true);
  }

  Future<void> _syncAll({bool silent = false}) async {
    if (_syncing) return;
    setState(() => _syncing = true);
    try {
      await widget.cloud.syncSnapshot(_snapshot);
      await _store.saveLocal(_snapshot, _localKey);
      final reps = await widget.cloud.listReports();
      if (!mounted) return;
      setState(() => _reports = reps);
      if (!silent) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Sincronizado con tu cuenta de ReportFlow.')),
        );
      }
    } catch (e) {
      if (!silent && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Sin conexión o error de sync: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _syncing = false);
    }
  }

  Future<void> _saveAndSync() async {
    await _store.saveLocal(_snapshot, _localKey);
    if (mounted) setState(() {});
    _syncAll(silent: true);
  }

  List<ActivityItem> get _filteredActivities {
    final q = _searchCtrl.text.trim().toLowerCase();
    return _snapshot.activities.where((a) {
      if (_filterFolder != null && a.folderName != _filterFolder) return false;
      if (_filterProject != null && a.projectName != _filterProject) return false;
      if (q.isNotEmpty) {
        final hay = '${a.title} ${a.indicator} ${a.notes} ${a.projectName} ${a.categoryName}'.toLowerCase();
        if (!hay.contains(q)) return false;
      }
      return true;
    }).toList();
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
    if (!_snapshot.folders.any((f) => f.name.toLowerCase() == name.toLowerCase())) {
      _snapshot.folders.add(FolderItem(name: name));
      await _saveAndSync();
    }
  }

  Future<void> _createProject() async {
    if (_snapshot.folders.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Crea una carpeta primero.')));
      return;
    }
    String selectedFolder = _filterFolder ?? _snapshot.folders.first.name;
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
                items: _snapshot.folders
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
      _snapshot.projects.add(ProjectItem(
        folderName: selectedFolder,
        name: nameCtrl.text.trim(),
        slug: slugCtrl.text.trim().toUpperCase(),
      ));
      await _saveAndSync();
    }
  }

  Future<void> _openForm({ActivityItem? existing, int? index, bool isDuplicate = false}) async {
    if (_snapshot.projects.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Crea primero una carpeta y un proyecto desde el menú lateral.')),
      );
      return;
    }
    final result = await Navigator.of(context).push<ActivityItem>(
      MaterialPageRoute(
        builder: (_) => ActivityFormScreen(
          snapshot: _snapshot,
          existing: existing,
          isDuplicate: isDuplicate,
        ),
      ),
    );
    if (result == null) return;
    if (index != null && !isDuplicate) {
      _snapshot.activities[index] = result;
    } else {
      _snapshot.activities.insert(0, result);
    }
    _snapshot.activities.sort((a, b) => b.activityDate.compareTo(a.activityDate));
    await _saveAndSync();
  }

  Future<void> _openReport(CloudReportItem report, {bool share = false}) async {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('Descargando ${report.fileName}...')),
    );
    try {
      final file = await widget.cloud.downloadReport(report);
      if (share) {
        await Share.shareXFiles([XFile(file.path)], text: report.reportTitle);
      } else {
        await OpenFilex.open(file.path);
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Error: $e')));
      }
    }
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
            Text('ReportFlow Mobile v1.5.1'),
          ],
        ),
        actions: [
          TextButton(onPressed: () => _openLink('https://wa.me/51994447715'), child: const Text('WhatsApp')),
          FilledButton(onPressed: () => Navigator.pop(ctx), child: const Text('Cerrar')),
        ],
      ),
    );
  }

  Widget _buildActivitiesTab() {
    final list = _filteredActivities;
    final projCount = list.map((a) => a.projectName).toSet().length;

    return RefreshIndicator(
      onRefresh: () => _syncAll(silent: false),
      child: Column(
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
                ? ListView(
                    children: const [
                      SizedBox(height: 80),
                      Padding(
                        padding: EdgeInsets.all(24),
                        child: Text(
                          'No hay actividades aún.\nDesliza hacia abajo para sincronizar con tu PC o pulsa «+ Actividad».',
                          textAlign: TextAlign.center,
                        ),
                      ),
                    ],
                  )
                : ListView.builder(
                    padding: const EdgeInsets.fromLTRB(16, 4, 16, 84),
                    itemCount: list.length,
                    itemBuilder: (ctx, idx) {
                      final act = list[idx];
                      final realIndex = _snapshot.activities.indexOf(act);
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
                                        _snapshot.activities.removeAt(realIndex);
                                        await _saveAndSync();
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
                                            label: Text(
                                              ev.platform == 'Otro' ? 'Abrir' : '${ev.platform} (Abrir)',
                                              style: const TextStyle(fontSize: 11),
                                            ),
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

  Widget _buildReportsTab() {
    return RefreshIndicator(
      onRefresh: () => _syncAll(silent: false),
      child: _reports.isEmpty
          ? ListView(
              children: const [
                SizedBox(height: 90),
                Icon(Icons.description_outlined, size: 54, color: Colors.grey),
                SizedBox(height: 12),
                Padding(
                  padding: EdgeInsets.symmetric(horizontal: 28),
                  child: Text(
                    'Aún no hay informes en tu cuenta.\nCada informe Word, PDF o Excel que generes en ReportFlow Desktop aparecerá aquí automáticamente.',
                    textAlign: TextAlign.center,
                  ),
                ),
              ],
            )
          : ListView.builder(
              padding: const EdgeInsets.all(14),
              itemCount: _reports.length,
              itemBuilder: (ctx, idx) {
                final rep = _reports[idx];
                final fmt = rep.fileFormat.toUpperCase();
                final color = fmt == 'PDF'
                    ? Colors.red.shade700
                    : (fmt == 'XLSX' ? Colors.green.shade700 : const Color(0xFF1E3A5F));
                return Card(
                  margin: const EdgeInsets.only(bottom: 10),
                  child: ListTile(
                    leading: Container(
                      width: 46,
                      height: 46,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(10)),
                      child: Text(fmt, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold, fontSize: 11)),
                    ),
                    title: Text(rep.reportTitle, style: const TextStyle(fontWeight: FontWeight.bold)),
                    subtitle: Text(
                      [
                        if (rep.projectName.isNotEmpty) rep.projectName,
                        if (rep.reportedMonths.isNotEmpty || rep.reportYear.isNotEmpty)
                          '${rep.reportedMonths} ${rep.reportYear}'.trim(),
                        if (rep.createdAt.length >= 10) rep.createdAt.substring(0, 10),
                      ].join(' · '),
                    ),
                    trailing: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        IconButton(
                          tooltip: 'Abrir',
                          icon: const Icon(Icons.download_rounded),
                          onPressed: () => _openReport(rep, share: false),
                        ),
                        IconButton(
                          tooltip: 'Compartir',
                          icon: const Icon(Icons.share_outlined),
                          onPressed: () => _openReport(rep, share: true),
                        ),
                      ],
                    ),
                    onTap: () => _openReport(rep, share: false),
                  ),
                );
              },
            ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(_tabIndex == 1 ? 'Mis Informes' : (_filterProject ?? _filterFolder ?? 'ReportFlow')),
        actions: [
          IconButton(
            tooltip: 'Sincronizar ahora',
            icon: _syncing
                ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.sync),
            onPressed: _syncing ? null : () => _syncAll(silent: false),
          ),
          IconButton(tooltip: 'Tema Claro/Oscuro', icon: const Icon(Icons.brightness_6), onPressed: widget.onToggleTheme),
        ],
      ),
      drawer: Drawer(
        child: ListView(
          padding: EdgeInsets.zero,
          children: [
            DrawerHeader(
              decoration: const BoxDecoration(color: Color(0xFF1E3A5F)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisAlignment: MainAxisAlignment.end,
                children: [
                  Row(
                    children: [
                      ClipRRect(
                        borderRadius: BorderRadius.circular(10),
                        child: Image.asset('assets/app_icon.png', width: 40, height: 40),
                      ),
                      const SizedBox(width: 10),
                      const Text('ReportFlow', style: TextStyle(color: Colors.white, fontSize: 22, fontWeight: FontWeight.bold)),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text(widget.cloud.email, style: const TextStyle(color: Color(0xFFBAE6FD), fontSize: 12)),
                  const Text('v1.5.1 · Sincronización en la nube', style: TextStyle(color: Color(0xFF94A3B8), fontSize: 11)),
                ],
              ),
            ),
            ListTile(
              leading: const Icon(Icons.list_alt),
              title: Text('Todas las actividades (${_snapshot.activities.length})'),
              selected: _filterFolder == null && _filterProject == null,
              onTap: () {
                setState(() {
                  _filterFolder = null;
                  _filterProject = null;
                  _tabIndex = 0;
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
            ..._snapshot.folders.map((f) {
              final projs = _snapshot.projects.where((p) => p.folderName == f.name).toList();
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
                              _tabIndex = 0;
                            });
                            Navigator.pop(context);
                          },
                        ))
                    .toList(),
              );
            }),
            const Divider(),
            ListTile(
              leading: const Icon(Icons.person_outline),
              title: const Text('Autor del programa'),
              onTap: () {
                Navigator.pop(context);
                _showAuthorDialog();
              },
            ),
            ListTile(
              leading: const Icon(Icons.logout, color: Colors.red),
              title: const Text('Cerrar sesión', style: TextStyle(color: Colors.red)),
              onTap: () async {
                Navigator.pop(context);
                await widget.cloud.signOut();
                widget.onSignedOut();
              },
            ),
          ],
        ),
      ),
      floatingActionButton: _tabIndex == 0
          ? FloatingActionButton.extended(
              onPressed: () => _openForm(),
              icon: const Icon(Icons.add),
              label: const Text('Actividad'),
            )
          : null,
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tabIndex,
        onDestinationSelected: (i) {
          setState(() => _tabIndex = i);
          if (i == 1) _syncAll(silent: true);
        },
        destinations: [
          const NavigationDestination(icon: Icon(Icons.checklist_rounded), label: 'Actividades'),
          NavigationDestination(
            icon: Badge(
              isLabelVisible: _reports.isNotEmpty,
              label: Text('${_reports.length}'),
              child: const Icon(Icons.description_outlined),
            ),
            label: 'Informes',
          ),
        ],
      ),
      body: _tabIndex == 0 ? _buildActivitiesTab() : _buildReportsTab(),
    );
  }
}
