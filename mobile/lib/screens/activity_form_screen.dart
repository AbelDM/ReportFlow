import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../models/reportflow_models.dart';

const List<String> kPlatforms = [
  'Facebook',
  'Instagram',
  'X (Twitter)',
  'YouTube',
  'LinkedIn',
  'TikTok',
  'Sitio web',
  'Google Drive',
  'Archivo local',
  'Otro',
];

class ActivityFormScreen extends StatefulWidget {
  final VaultSnapshot snapshot;
  final ActivityItem? existing;
  final bool isDuplicate;

  const ActivityFormScreen({
    super.key,
    required this.snapshot,
    this.existing,
    this.isDuplicate = false,
  });

  @override
  State<ActivityFormScreen> createState() => _ActivityFormScreenState();
}

class _ActivityFormScreenState extends State<ActivityFormScreen> {
  final _titleCtrl = TextEditingController();
  final _indCtrl = TextEditingController();
  final _notesCtrl = TextEditingController();
  final _evUrlCtrl = TextEditingController();

  String? _selectedFolder;
  String? _selectedProject;
  String? _selectedCategory;
  String _selectedPlatform = 'Facebook';
  DateTime _selectedDate = DateTime.now();
  List<EvidenceItem> _evidences = [];

  @override
  void initState() {
    super.initState();
    final ex = widget.existing;
    if (ex != null) {
      _titleCtrl.text = ex.title;
      _indCtrl.text = ex.indicator;
      _notesCtrl.text = ex.notes;
      _selectedFolder = ex.folderName;
      _selectedProject = ex.projectName;
      _selectedCategory = ex.categoryName;
      _selectedDate = DateTime.tryParse(ex.activityDate) ?? DateTime.now();
      _evidences = ex.evidences
          .map((e) => EvidenceItem(platform: e.platform, url: e.url, label: e.label))
          .toList();
    } else {
      if (widget.snapshot.folders.isNotEmpty) {
        _selectedFolder = widget.snapshot.folders.first.name;
        final projs = _projectsForFolder(_selectedFolder!);
        if (projs.isNotEmpty) _selectedProject = projs.first.name;
      }
      if (widget.snapshot.categories.isNotEmpty) {
        _selectedCategory = widget.snapshot.categories.first;
      }
    }
  }

  List<ProjectItem> _projectsForFolder(String folder) =>
      widget.snapshot.projects.where((p) => p.folderName == folder).toList();

  List<IndicatorItem> _indicatorsForProject() {
    if (_selectedFolder == null || _selectedProject == null) return [];
    return widget.snapshot.indicators
        .where((i) => i.folderName == _selectedFolder && i.projectName == _selectedProject)
        .toList();
  }

  void _addEvidence() {
    final url = _evUrlCtrl.text.trim();
    if (url.isEmpty) return;
    setState(() {
      _evidences.add(EvidenceItem(platform: _selectedPlatform, url: url));
      _evUrlCtrl.clear();
    });
  }

  Future<void> _pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _selectedDate,
      firstDate: DateTime(2020),
      lastDate: DateTime(2035),
    );
    if (picked != null) {
      setState(() => _selectedDate = picked);
    }
  }

  void _save() {
    if (_evUrlCtrl.text.trim().isNotEmpty) {
      _addEvidence();
    }
    if (_titleCtrl.text.trim().isEmpty || _selectedFolder == null || _selectedProject == null || _selectedCategory == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Completa Título, Carpeta, Proyecto y Categoría.')),
      );
      return;
    }

    final item = ActivityItem(
      folderName: _selectedFolder!,
      projectName: _selectedProject!,
      categoryName: _selectedCategory!,
      title: _titleCtrl.text.trim(),
      activityDate: DateFormat('yyyy-MM-dd').format(_selectedDate),
      indicator: _indCtrl.text.trim(),
      notes: _notesCtrl.text.trim(),
      updatedAt: DateFormat('yyyy-MM-dd HH:mm:ss').format(DateTime.now()),
      evidences: _evidences,
    );
    Navigator.of(context).pop(item);
  }

  @override
  Widget build(BuildContext context) {
    final folders = widget.snapshot.folders.map((f) => f.name).toList();
    final projects = _selectedFolder != null
        ? _projectsForFolder(_selectedFolder!).map((p) => p.name).toList()
        : <String>[];
    final indicators = _indicatorsForProject();

    return Scaffold(
      appBar: AppBar(
        title: Text(widget.existing == null
            ? 'Nueva Actividad'
            : (widget.isDuplicate ? 'Duplicar Actividad' : 'Editar Actividad')),
        actions: [
          TextButton(
            onPressed: _save,
            child: const Text('GUARDAR', style: TextStyle(fontWeight: FontWeight.bold)),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          TextField(
            controller: _titleCtrl,
            decoration: const InputDecoration(
              labelText: 'Título de la actividad *',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: folders.contains(_selectedFolder) ? _selectedFolder : null,
            decoration: const InputDecoration(labelText: 'Carpeta *', border: OutlineInputBorder()),
            items: folders.map((f) => DropdownMenuItem(value: f, child: Text(f))).toList(),
            onChanged: (val) {
              setState(() {
                _selectedFolder = val;
                final ps = val != null ? _projectsForFolder(val) : <ProjectItem>[];
                _selectedProject = ps.isNotEmpty ? ps.first.name : null;
              });
            },
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: projects.contains(_selectedProject) ? _selectedProject : null,
            decoration: const InputDecoration(labelText: 'Proyecto *', border: OutlineInputBorder()),
            items: projects.map((p) => DropdownMenuItem(value: p, child: Text(p))).toList(),
            onChanged: (val) => setState(() => _selectedProject = val),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: widget.snapshot.categories.contains(_selectedCategory) ? _selectedCategory : null,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'Categoría *', border: OutlineInputBorder()),
            items: widget.snapshot.categories
                .map((c) => DropdownMenuItem(value: c, child: Text(c, overflow: TextOverflow.ellipsis)))
                .toList(),
            onChanged: (val) => setState(() => _selectedCategory = val),
          ),
          const SizedBox(height: 12),
          ListTile(
            contentPadding: const EdgeInsets.symmetric(horizontal: 12),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(8),
              side: BorderSide(color: Theme.of(context).colorScheme.outline),
            ),
            leading: const Icon(Icons.calendar_today),
            title: const Text('Fecha de actividad'),
            subtitle: Text(DateFormat('dd/MM/yyyy').format(_selectedDate)),
            onTap: _pickDate,
          ),
          const SizedBox(height: 12),
          if (indicators.isNotEmpty) ...[
            DropdownButtonFormField<String>(
              isExpanded: true,
              decoration: const InputDecoration(
                labelText: 'Seleccionar indicador / subindicador del proyecto',
                border: OutlineInputBorder(),
              ),
              items: indicators
                  .map((i) => DropdownMenuItem(
                        value: i.fullLabel,
                        child: Text(i.displayLabel, overflow: TextOverflow.ellipsis),
                      ))
                  .toList(),
              onChanged: (val) {
                if (val != null) _indCtrl.text = val;
              },
            ),
            const SizedBox(height: 8),
          ],
          TextField(
            controller: _indCtrl,
            decoration: const InputDecoration(
              labelText: 'Indicador',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 16),
          const Text('Evidencias (puedes agregar varios enlaces)', style: TextStyle(fontWeight: FontWeight.bold)),
          const SizedBox(height: 8),
          Row(
            children: [
              SizedBox(
                width: 128,
                child: DropdownButtonFormField<String>(
                  value: _selectedPlatform,
                  isExpanded: true,
                  decoration: const InputDecoration(border: OutlineInputBorder(), contentPadding: EdgeInsets.symmetric(horizontal: 8, vertical: 10)),
                  items: kPlatforms.map((p) => DropdownMenuItem(value: p, child: Text(p, overflow: TextOverflow.ellipsis))).toList(),
                  onChanged: (v) => setState(() => _selectedPlatform = v ?? 'Otro'),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: TextField(
                  controller: _evUrlCtrl,
                  decoration: const InputDecoration(hintText: 'https://...', border: OutlineInputBorder(), contentPadding: EdgeInsets.symmetric(horizontal: 10, vertical: 10)),
                ),
              ),
              const SizedBox(width: 6),
              IconButton.filled(onPressed: _addEvidence, icon: const Icon(Icons.add)),
            ],
          ),
          const SizedBox(height: 8),
          ..._evidences.asMap().entries.map((entry) {
            final idx = entry.key;
            final ev = entry.value;
            return Card(
              child: ListTile(
                dense: true,
                leading: Chip(label: Text(ev.platform, style: const TextStyle(fontSize: 11))),
                title: Text(ev.url, maxLines: 1, overflow: TextOverflow.ellipsis),
                trailing: IconButton(
                  icon: const Icon(Icons.close, color: Colors.red),
                  onPressed: () => setState(() => _evidences.removeAt(idx)),
                ),
              ),
            );
          }),
          const SizedBox(height: 12),
          TextField(
            controller: _notesCtrl,
            maxLines: 3,
            decoration: const InputDecoration(
              labelText: 'Observaciones (opcional)',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 20),
          FilledButton.icon(
            onPressed: _save,
            icon: const Icon(Icons.save),
            label: const Text('Guardar actividad'),
          ),
        ],
      ),
    );
  }
}
