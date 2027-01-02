import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_crashlytics/firebase_crashlytics.dart';
import 'package:flutter/foundation.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:smart_attendance_mobile/config/app_config.dart';
import 'package:smart_attendance_mobile/core/error/staging_reporter.dart';

import 'src/checked_recorder.dart';

/// Supplied only by the independently reviewed QA build, never by remote
/// settings. Matching this tuple does not establish privacy approval by itself.
typedef ReviewedTarget = ({
  String apiBaseUrl,
  String firebaseProject,
  String firebaseApp,
  String version,
  String buildNumber,
  String certificateSha256,
});

/// Requires an already initialized, collection-disabled staging Firebase app.
/// Never initializes Firebase. Returns only a revocation handle.
Future<AsyncCallback?> attachStagingCrashlytics({
  required AppConfig config,
  required ReviewedTarget? approval,
}) async {
  if (approval == null ||
      kIsWeb ||
      defaultTargetPlatform != TargetPlatform.android ||
      config.environment != AppEnvironment.staging ||
      config.apiBaseUrl != approval.apiBaseUrl ||
      approval.firebaseApp.trim().isEmpty ||
      approval.firebaseProject.trim().isEmpty ||
      !RegExp(r'^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$')
          .hasMatch(approval.version) ||
      !RegExp(r'^[1-9][0-9]{0,9}$').hasMatch(approval.buildNumber) ||
      int.parse(approval.buildNumber) > 2100000000 ||
      !RegExp(r'^[a-f0-9]{64}$').hasMatch(approval.certificateSha256)) {
    return null;
  }
  try {
    final validated = AppConfig.create(
      apiBaseUrl: config.apiBaseUrl,
      environmentName: 'staging',
      extraHeaderName: config.extraHeaderName,
      extraHeaderValue: config.extraHeaderValue,
    );
    if (validated.apiUri.scheme != 'https' ||
        validated.apiBaseUrl != config.apiBaseUrl) {
      return null;
    }
    final package = await PackageInfo.fromPlatform().timeout(
      const Duration(seconds: 3),
    );
    if (package.packageName != 'com.smartattendance.employee.staging' ||
        package.version != approval.version ||
        package.buildNumber != approval.buildNumber ||
        // package_info_plus supplies an uppercase SHA-256 on Android. This
        // is an extra check, not a replacement for offline APK verification.
        package.buildSignature.toLowerCase() != approval.certificateSha256) {
      return null;
    }

    final options = Firebase.app().options;
    if (options.projectId != approval.firebaseProject ||
        options.appId != approval.firebaseApp) {
      return null;
    }
    final sdk = FirebaseCrashlytics.instance;
    if (sdk.app.options.appId != approval.firebaseApp ||
        sdk.app.options.projectId != approval.firebaseProject) {
      return null;
    }
    final reporter = StagingReporter(
      collectionEnabled: () => sdk.isCrashlyticsCollectionEnabled,
      setCollectionEnabled: sdk.setCrashlyticsCollectionEnabled,
      deleteUnsentReports: sdk.deleteUnsentReports,
      recordError: checkedRecorder(sdk.recordError),
    );
    final installed = await reporter.install(
      environment: config.environment,
      reviewed: true,
    );
    return installed ? reporter.stop : null;
  } catch (_) {
    return null;
  }
}
