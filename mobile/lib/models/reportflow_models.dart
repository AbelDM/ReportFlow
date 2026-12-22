/// Modelos de datos portables compatibles con ReportFlow Desktop (.rfvault).

class EvidenceItem {
  String platform;
  String url;
  String label;

  EvidenceItem({required this.platform, required this.url, this.label = ''});

  factory EvidenceItem.fromJson(Map<String, dynamic> j) => EvidenceItem(
        platform: (j['platform'] ?? 'Otro').toString(),
        url: (j['url'] ?? '').toString(),
        label: (j['label'] ?? '').toString(),
      );

  Map<String, dynamic> toJson() => {
        'platform': platform,
        'url': url,
        'label': label,
      };
}

class FolderItem {
  String name;
  String description;

  FolderItem({required this.name, this.description = ''});

  factory FolderItem.fromJson(Map<String, dynamic> j) => FolderItem(
        name: (j['name'] ?? '').toString(),
        description: (j['description'] ?? '').toString(),
      );

  Map<String, dynamic> toJson() => {'name': name, 'description': description};
}

class ProjectItem {
  String folderName;
  String name;
  String slug;
  String coordinator;
  String locations;
  String startDate;
  String endDate;
  String description;

  ProjectItem({
    required this.folderName,
    required this.name,
    this.slug = '',
    this.coordinator = '',
    this.locations = '',
    this.startDate = '',
    this.endDate = '',
    this.description = '',
  });

  factory ProjectItem.fromJson(Map<String, dynamic> j) => ProjectItem(
        folderName: (j['folder_name'] ?? '').toString(),
        name: (j['name'] ?? '').toString(),
        slug: (j['slug'] ?? '').toString(),
        coordinator: (j['coordinator'] ?? '').toString(),
        locations: (j['locations'] ?? '').toString(),
        startDate: (j['start_date'] ?? '').toString(),
        endDate: (j['end_date'] ?? '').toString(),
        description: (j['description'] ?? '').toString(),
      );

  Map<String, dynamic> toJson() => {
        'folder_name': folderName,
        'name': name,
        'slug': slug,
        'coordinator': coordinator,
        'locations': locations,
        'start_date': startDate,
        'end_date': endDate,
        'description': description,
      };
}

class IndicatorItem {
  String folderName;
  String projectName;
  String code;
  String name;
  String parentCode;
  String parentName;

  IndicatorItem({
    required this.folderName,
    required this.projectName,
    this.code = '',
    required this.name,
    this.parentCode = '',
    this.parentName = '',
  });

  String get displayLabel {
    final base = code.isNotEmpty ? '$code — $name' : name;
    return parentName.isNotEmpty ? '↳ $base' : base;
  }

  String get fullLabel {
    final base = code.isNotEmpty ? '$code — $name' : name;
    if (parentName.isNotEmpty && parentCode.isNotEmpty) {
      return '$parentCode / $base';
    }
    return base;
  }

  factory IndicatorItem.fromJson(Map<String, dynamic> j) => IndicatorItem(
        folderName: (j['folder_name'] ?? '').toString(),
        projectName: (j['project_name'] ?? '').toString(),
        code: (j['code'] ?? '').toString(),
        name: (j['name'] ?? '').toString(),
        parentCode: (j['parent_code'] ?? '').toString(),
        parentName: (j['parent_name'] ?? '').toString(),
      );

  Map<String, dynamic> toJson() => {
        'folder_name': folderName,
        'project_name': projectName,
        'code': code,
        'name': name,
        'parent_code': parentCode,
        'parent_name': parentName,
      };
}

class ActivityItem {
  String folderName;
  String projectName;
  String categoryName;
  String title;
  String activityDate; // YYYY-MM-DD
  String indicator;
  String notes;
  String updatedAt;
  List<EvidenceItem> evidences;

  ActivityItem({
    required this.folderName,
    required this.projectName,
    required this.categoryName,
    required this.title,
    required this.activityDate,
    this.indicator = '',
    this.notes = '',
    this.updatedAt = '',
    List<EvidenceItem>? evidences,
  }) : evidences = evidences ?? [];

  factory ActivityItem.fromJson(Map<String, dynamic> j) {
    final rawEvs = (j['evidences'] as List?) ?? [];
    return ActivityItem(
      folderName: (j['folder_name'] ?? '').toString(),
      projectName: (j['project_name'] ?? '').toString(),
      categoryName: (j['category_name'] ?? '').toString(),
      title: (j['title'] ?? '').toString(),
      activityDate: (j['activity_date'] ?? '').toString(),
      indicator: (j['indicator'] ?? '').toString(),
      notes: (j['notes'] ?? '').toString(),
      updatedAt: (j['updated_at'] ?? '').toString(),
      evidences: rawEvs
          .whereType<Map<String, dynamic>>()
          .map(EvidenceItem.fromJson)
          .where((e) => e.url.trim().isNotEmpty)
          .toList(),
    );
  }

  Map<String, dynamic> toJson() => {
        'folder_name': folderName,
        'project_name': projectName,
        'category_name': categoryName,
        'title': title,
        'activity_date': activityDate,
        'indicator': indicator,
        'notes': notes,
        'updated_at': updatedAt,
        'evidences': evidences.map((e) => e.toJson()).toList(),
      };
}

class VaultSnapshot {
  List<FolderItem> folders;
  List<ProjectItem> projects;
  List<IndicatorItem> indicators;
  List<String> categories;
  List<ActivityItem> activities;
  Map<String, String> settings;

  static const List<String> defaultCategories = [
    'Diseño gráfico',
    'Publicación en redes sociales',
    'Soporte TI',
    'Registro fotográfico',
    'Registro de Filmación',
    'Edición de video',
    'Edición de audio',
    'Creación de materiales audiovisuales',
    'Organización de material audiovisual (selección, archivo, etc.)',
    'Actualización web',
  ];

  VaultSnapshot({
    List<FolderItem>? folders,
    List<ProjectItem>? projects,
    List<IndicatorItem>? indicators,
    List<String>? categories,
    List<ActivityItem>? activities,
    Map<String, String>? settings,
  })  : folders = folders ?? [],
        projects = projects ?? [],
        indicators = indicators ?? [],
        categories = categories ?? List<String>.from(defaultCategories),
        activities = activities ?? [],
        settings = settings ??
            {
              'org_name': '',
              'author_name': 'Abel Daza',
              'author_role': '',
              'default_report_title': 'Informe de Actividades',
            };

  factory VaultSnapshot.fromJson(Map<String, dynamic> j) {
    final rawCats = ((j['categories'] as List?) ?? [])
        .map((c) => c is Map ? (c['name'] ?? '').toString() : c.toString())
        .where((s) => s.trim().isNotEmpty)
        .toList();
    final rawSettings = <String, String>{};
    if (j['settings'] is Map) {
      (j['settings'] as Map).forEach((k, v) {
        rawSettings[k.toString()] = (v ?? '').toString();
      });
    }
    return VaultSnapshot(
      folders: ((j['folders'] as List?) ?? [])
          .whereType<Map<String, dynamic>>()
          .map(FolderItem.fromJson)
          .toList(),
      projects: ((j['projects'] as List?) ?? [])
          .whereType<Map<String, dynamic>>()
          .map(ProjectItem.fromJson)
          .toList(),
      indicators: ((j['project_indicators'] as List?) ?? [])
          .whereType<Map<String, dynamic>>()
          .map(IndicatorItem.fromJson)
          .toList(),
      categories: rawCats.isEmpty ? List<String>.from(defaultCategories) : rawCats,
      activities: ((j['activities'] as List?) ?? [])
          .whereType<Map<String, dynamic>>()
          .map(ActivityItem.fromJson)
          .toList(),
      settings: rawSettings,
    );
  }

  Map<String, dynamic> toJson() => {
        'schema_version': 1,
        'exported_at': DateTime.now().toIso8601String().replaceFirst('T', ' ').substring(0, 19),
        'folders': folders.map((f) => f.toJson()).toList(),
        'projects': projects.map((p) => p.toJson()).toList(),
        'project_indicators': indicators.map((i) => i.toJson()).toList(),
        'categories': categories.map((c) => {'name': c}).toList(),
        'activities': activities.map((a) => a.toJson()).toList(),
        'settings': settings,
      };
}
