import 'dart:io';

import 'package:path_provider/path_provider.dart';

import '../models/reportflow_models.dart';
import 'vault_crypto.dart';

/// Almacenamiento local cifrado AES-256-GCM y motor de fusión con la bóveda de Desktop.
class LocalVaultStore {
  static const String localVaultFile = 'reportflow_local.rfvault';

  Future<File> _getLocalFile() async {
    final dir = await getApplicationDocumentsDirectory();
    return File('${dir.path}/$localVaultFile');
  }

  Future<bool> hasLocalVault() async {
    final file = await _getLocalFile();
    return file.exists();
  }

  Future<VaultSnapshot> loadLocal(String password) async {
    final file = await _getLocalFile();
    if (!await file.exists()) {
      return VaultSnapshot();
    }
    final raw = await file.readAsString();
    final map = await VaultCrypto.decryptPayload(raw, password);
    return VaultSnapshot.fromJson(map);
  }

  Future<void> saveLocal(VaultSnapshot snapshot, String password) async {
    final file = await _getLocalFile();
    final encrypted = await VaultCrypto.encryptPayload(snapshot.toJson(), password);
    await file.writeAsString(encrypted);
  }

  Future<File> exportShareableVault(VaultSnapshot snapshot, String password) async {
    final dir = await getTemporaryDirectory();
    final outFile = File('${dir.path}/reportflow_sync.rfvault');
    final encrypted = await VaultCrypto.encryptPayload(snapshot.toJson(), password);
    await outFile.writeAsString(encrypted);
    return outFile;
  }

  /// Fusiona un snapshot importado en el snapshot actual sin duplicar registros.
  static Map<String, int> mergeInto(VaultSnapshot target, VaultSnapshot incoming) {
    int foldersAdded = 0;
    int projectsAdded = 0;
    int activitiesAdded = 0;
    int activitiesUpdated = 0;

    final catLower = target.categories.map((e) => e.toLowerCase()).toSet();
    for (final c in incoming.categories) {
      if (c.trim().isNotEmpty && catLower.add(c.trim().toLowerCase())) {
        target.categories.add(c.trim());
      }
    }

    final folderLower = target.folders.map((f) => f.name.toLowerCase()).toSet();
    for (final f in incoming.folders) {
      if (f.name.trim().isNotEmpty && folderLower.add(f.name.trim().toLowerCase())) {
        target.folders.add(f);
        foldersAdded++;
      }
    }

    final projKeys = target.projects
        .map((p) => '${p.folderName.toLowerCase()}||${p.name.toLowerCase()}')
        .toSet();
    for (final p in incoming.projects) {
      final k = '${p.folderName.toLowerCase()}||${p.name.toLowerCase()}';
      if (projKeys.add(k)) {
        target.projects.add(p);
        projectsAdded++;
      }
    }

    final indKeys = target.indicators
        .map((i) =>
            '${i.folderName.toLowerCase()}||${i.projectName.toLowerCase()}||${i.code.toLowerCase()}||${i.name.toLowerCase()}')
        .toSet();
    for (final i in incoming.indicators) {
      final k =
          '${i.folderName.toLowerCase()}||${i.projectName.toLowerCase()}||${i.code.toLowerCase()}||${i.name.toLowerCase()}';
      if (indKeys.add(k)) {
        target.indicators.add(i);
      }
    }

    final actIndex = <String, int>{};
    for (int i = 0; i < target.activities.length; i++) {
      final a = target.activities[i];
      actIndex['${a.projectName.toLowerCase()}||${a.title.toLowerCase()}||${a.activityDate}'] = i;
    }

    for (final inc in incoming.activities) {
      final k = '${inc.projectName.toLowerCase()}||${inc.title.toLowerCase()}||${inc.activityDate}';
      if (!actIndex.containsKey(k)) {
        target.activities.add(inc);
        actIndex[k] = target.activities.length - 1;
        activitiesAdded++;
      } else {
        final idx = actIndex[k]!;
        final local = target.activities[idx];
        if (inc.updatedAt.compareTo(local.updatedAt) > 0) {
          target.activities[idx] = inc;
          activitiesUpdated++;
        }
      }
    }

    target.activities.sort((a, b) => b.activityDate.compareTo(a.activityDate));

    incoming.settings.forEach((k, v) {
      if ((target.settings[k] ?? '').isEmpty && v.isNotEmpty) {
        target.settings[k] = v;
      }
    });

    return {
      'folders_added': foldersAdded,
      'projects_added': projectsAdded,
      'activities_added': activitiesAdded,
      'activities_updated': activitiesUpdated,
    };
  }
}
