import 'dart:async';

import 'package:attendance_crash_staging/crash_staging.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_core_platform_interface/test.dart';
import 'package:firebase_crashlytics_platform_interface/test.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:smart_attendance_mobile/config/app_config.dart';

const ReviewedTarget target = (
  apiBaseUrl: 'https://api.staging.example.test/api/v1',
  firebaseProject: 'qa-example',
  firebaseApp: '1:123:android:abc',
  version: '1.0.0',
  buildNumber: '17',
  certificateSha256:
      'abcdef0123456789abcdef0123456789abcdef0123456789abcdef0123456789',
);
final staging = AppConfig.create(
  apiBaseUrl: target.apiBaseUrl,
  environmentName: 'staging',
);

class _Core implements TestFirebaseCoreHostApi {
  @override
  Future<List<CoreInitializeResponse>> initializeCore() async => [
    CoreInitializeResponse(
      name: defaultFirebaseAppName,
      options: CoreFirebaseOptions(
        apiKey: 'synthetic',
        projectId: target.firebaseProject,
        appId: target.firebaseApp,
        messagingSenderId: '123',
      ),
      pluginConstants: {
        'plugins.flutter.io/firebase_crashlytics': {
          'isCrashlyticsCollectionEnabled': false,
        },
      },
    ),
  ];

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _Native implements TestFirebaseCrashlyticsHostApi {
  final calls = <String>[];
  final recorded = Completer<RecordErrorRequest>();
  bool failDeletion = false;
  Completer<void>? pendingWrite;
  final purges = <Completer<void>>[];

  @override
  Future<bool> setCrashlyticsCollectionEnabled(bool enabled) async {
    calls.add('collection=$enabled');
    return enabled;
  }

  @override
  Future<void> deleteUnsentReports() async {
    calls.add('delete');
    if (purges.isNotEmpty) purges.removeAt(0).complete();
    if (failDeletion) throw StateError('unavailable');
  }

  @override
  Future<void> recordError(RecordErrorRequest request) async {
    calls.add('record');
    recorded.complete(request);
    await pendingWrite?.future;
  }

  @override
  dynamic noSuchMethod(Invocation invocation) {
    calls.add('unexpected: ${invocation.memberName}');
    return super.noSuchMethod(invocation);
  }
}

void package({
  String suffix = '.staging',
  String build = '17',
  String? signature,
  String version = '1.0.0',
}) {
  PackageInfo.setMockInitialValues(
    appName: 'QA',
    packageName: 'com.smartattendance.employee$suffix',
    version: version,
    buildNumber: build,
    buildSignature: signature ?? target.certificateSha256.toUpperCase(),
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late _Native native;
  setUpAll(() async {
    TestFirebaseCoreHostApi.setUp(_Core());
    await Firebase.initializeApp();
  });
  setUp(() {
    native = _Native();
    TestFirebaseCrashlyticsHostApi.setUp(native);
    package();
    debugDefaultTargetPlatformOverride = TargetPlatform.android;
  });
  tearDown(() {
    TestFirebaseCrashlyticsHostApi.setUp(null);
    debugDefaultTargetPlatformOverride = null;
  });

  Future<AsyncCallback?> attach({
    ReviewedTarget? approval = target,
    AppConfig? config,
  }) => attachStagingCrashlytics(config: config ?? staging, approval: approval);

  test(
    'missing review or mismatched endpoint and environment stay disconnected',
    () async {
      expect(await attach(approval: null), isNull);
      expect(
        await attach(
          config: AppConfig.create(
            apiBaseUrl: 'https://api.example.test/api/v1',
            environmentName: 'production',
          ),
        ),
        isNull,
      );
      expect(
        await attach(
          config: AppConfig.create(
            apiBaseUrl: 'https://stg.example.test/api/v1',
            environmentName: 'staging',
          ),
        ),
        isNull,
      );
      debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
      expect(await attach(), isNull);
      expect(native.calls, isEmpty);
    },
  );

  test('USB staging cannot opt in even with matching review', () async {
    const usb = 'http://127.0.0.1:18080/api/v1';
    expect(
      await attach(
        config: AppConfig.create(apiBaseUrl: usb, environmentName: 'staging'),
        approval: (
          apiBaseUrl: usb,
          firebaseProject: target.firebaseProject,
          firebaseApp: target.firebaseApp,
          buildNumber: target.buildNumber,
          version: target.version,
          certificateSha256: target.certificateSha256,
        ),
      ),
      isNull,
    );
    expect(native.calls, isEmpty);
  });

  test('rejects production package and unreviewed build', () async {
    package(suffix: '');
    expect(await attach(), isNull);
    package(build: '18');
    expect(await attach(), isNull);
    expect(native.calls, isEmpty);
  });

  test('rejects a repackaged or unsigned build and version mismatch', () async {
    for (final signature in ['', 'a' * 64, 'not-a-digest']) {
      package(signature: signature);
      expect(await attach(), isNull);
    }
    package(version: '1.0.1');
    expect(await attach(), isNull);
    expect(native.calls, isEmpty);
  });

  test('matching malformed approval and package cannot opt in', () async {
    for (final field in ['certificate', 'version', 'build']) {
      final approval = (
        apiBaseUrl: target.apiBaseUrl,
        firebaseProject: target.firebaseProject,
        firebaseApp: target.firebaseApp,
        certificateSha256: field == 'certificate'
            ? ''
            : target.certificateSha256,
        version: field == 'version' ? 'untracked' : target.version,
        buildNumber: field == 'build' ? '2100000001' : target.buildNumber,
      );
      package(
        signature: approval.certificateSha256,
        version: approval.version,
        build: approval.buildNumber,
      );
      expect(await attach(approval: approval), isNull);
    }
    expect(native.calls, isEmpty);
  });

  test(
    'a directly constructed config cannot bypass staging header checks',
    () async {
      final invalid = AppConfig(
        apiBaseUrl: target.apiBaseUrl,
        environment: AppEnvironment.staging,
        connectTimeout: const Duration(seconds: 1),
        receiveTimeout: const Duration(seconds: 1),
        extraHeaderName: 'X-Test',
        extraHeaderValue: 'qa',
      );
      expect(await attach(config: invalid), isNull);
      expect(native.calls, isEmpty);
    },
  );

  test('project and Firebase app must both match', () async {
    for (final wrongProject in [true, false]) {
      expect(
        await attach(
          approval: (
            firebaseProject: wrongProject ? 'other' : target.firebaseProject,
            firebaseApp: wrongProject ? target.firebaseApp : 'other',
            buildNumber: target.buildNumber,
            version: target.version,
            certificateSha256: target.certificateSha256,
            apiBaseUrl: target.apiBaseUrl,
          ),
        ),
        isNull,
      );
    }
    expect(native.calls, isEmpty);
  });

  test('deletion failure prevents registration', () async {
    final previous = FlutterError.onError;
    native.failDeletion = true;
    expect(await attach(), isNull);
    expect(FlutterError.onError, same(previous));
    expect(native.calls, [
      'collection=false',
      'delete',
      'collection=false',
      'delete',
    ]);
  });

  for (final lateSuccess in [false, true]) {
    test(
      'pending SDK write stops queued reports, late success=$lateSuccess',
      () async {
        final previous = FlutterError.onError;
        final platformHook = PlatformDispatcher.instance.onError;
        FlutterError.onError = (_) {};
        final originalHook = FlutterError.onError;
        addTearDown(() => FlutterError.onError = previous);
        final revoke = (await attach())!;
        addTearDown(revoke);
        final pending = native.pendingWrite = Completer<void>();
        final cleanup = Completer<void>();
        native.purges.add(cleanup);
        final details = FlutterErrorDetails(exception: StateError('private'));
        FlutterError.onError!(details);
        FlutterError.onError!(details);
        const limit = Duration(seconds: 2);
        await native.recorded.future.timeout(limit);
        if (lateSuccess) {
          await revoke();
          await cleanup.future.timeout(limit);
          final extra = Completer<void>();
          native.purges.add(extra);
          pending.complete();
          await extra.future.timeout(limit);
        } else {
          pending.completeError(StateError('write failed'));
          await cleanup.future.timeout(limit);
        }
        await Future<void>.delayed(Duration.zero);
        expect(FlutterError.onError, same(originalHook));
        expect(PlatformDispatcher.instance.onError, same(platformHook));
        FlutterError.onError!(details);
        await revoke();
        expect(native.calls, [
          'collection=false',
          'delete',
          'record',
          'collection=false',
          'delete',
          if (lateSuccess) 'delete',
        ]);
      },
    );
  }

  for (final fatal in [true, false]) {
    test(
      'SDK serializes only sanitized fields and detaches, fatal=$fatal',
      () async {
        final dispatcher = PlatformDispatcher.instance;
        final previous = dispatcher.onError;
        final flutter = FlutterError.onError;
        dispatcher.onError = (_, _) => true;
        FlutterError.onError = (_) {};
        final platformHook = dispatcher.onError;
        final flutterHook = FlutterError.onError;
        addTearDown(() {
          dispatcher.onError = previous;
          FlutterError.onError = flutter;
        });
        final revoke = (await attach())!;
        addTearDown(revoke);
        expect(await attach(), isNull);
        final error = StateError('private-value');
        final trace = StackTrace.fromString(
          'package:smart_attendance_mobile/features/driver/private-value.dart:63:42',
        );
        if (fatal) {
          dispatcher.onError!(error, trace);
        } else {
          FlutterError.onError!(
            FlutterErrorDetails(exception: error, stack: trace),
          );
        }
        final request = await native.recorded.future.timeout(
          const Duration(seconds: 2),
        );
        expect(request.exception, 'state');
        expect(request.reason, 'driver');
        expect(
          request.information,
          matches(
            RegExp(
              r'^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$',
            ),
          ),
        );
        expect(request.fatal, fatal);
        final frame = request.stackTraceElements.single;
        expect(frame.method, 'driver');
        expect(frame.file, endsWith('crash_diagnostics.dart'));
        expect(frame.line, '1');
        await Future<void>.delayed(Duration.zero);
        await revoke();
        expect(dispatcher.onError, same(platformHook));
        expect(FlutterError.onError, same(flutterHook));
        expect(native.calls, [
          'collection=false',
          'delete',
          'record',
          'collection=false',
          'delete',
        ]);
      },
    );
  }
}
