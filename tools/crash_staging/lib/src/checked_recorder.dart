import 'package:smart_attendance_mobile/core/error/crash_diagnostics.dart';

// Independent egress contract. Expanding the app's redactor must not
// automatically expand what this QA target accepts for the vendor SDK.
const _kinds = {'format', 'state', 'timeout', 'framework', 'unknown'};
const _modules = {
  'app',
  'attendance',
  'auth',
  'biometric',
  'cleaning',
  'driver',
  'emergency',
  'patrol',
  'profile',
  'roster',
  'team_schedule',
};
final _correlation = RegExp(
  r'^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$',
);

/// Throw without echoing rejected data so StagingReporter stops and purges.
CrashRecorder checkedRecorder(CrashRecorder record) {
  return (
    exception,
    stack, {
    required reason,
    required information,
    required printDetails,
    required fatal,
  }) async {
    if (printDetails ||
        !_kinds.contains(exception) ||
        !_modules.contains(reason) ||
        information.length != 1) {
      throw const FormatException('Invalid QA diagnostic');
    }
    final id = information.single;
    final frame =
        '#0      $reason (package:smart_attendance_mobile/core/error/crash_diagnostics.dart:1:1)';
    if (!_correlation.hasMatch(id) || stack.toString() != frame) {
      throw const FormatException('Invalid QA diagnostic');
    }

    // Do not forward mutable collections or caller-owned stack objects.
    await record(
      exception,
      StackTrace.fromString(frame),
      reason: reason,
      information: List<String>.unmodifiable([id]),
      printDetails: false,
      fatal: fatal,
    );
  };
}
