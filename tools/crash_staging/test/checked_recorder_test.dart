import 'package:attendance_crash_staging/src/checked_recorder.dart';
import 'package:flutter_test/flutter_test.dart';

const _id = '12345678-abcd-4000-8abc-123456789abc';
const _frame =
    '#0      auth (package:smart_attendance_mobile/core/error/crash_diagnostics.dart:1:1)';

void main() {
  var writes = 0;
  late StackTrace sentStack;
  late List<String> sentInfo;
  final record = checkedRecorder((
    exception,
    stack, {
    required reason,
    required information,
    required printDetails,
    required fatal,
  }) async {
    writes++;
    sentStack = stack;
    sentInfo = information;
  });
  setUp(() => writes = 0);

  Future<void> send({
    String error = 'unknown',
    String module = 'auth',
    String trace = _frame,
    List<String> info = const [_id],
    bool verbose = false,
  }) => record(
    error,
    StackTrace.fromString(trace),
    reason: module,
    information: info,
    printDetails: verbose,
    fatal: true,
  );

  final invalid = <String, Future<void> Function()>{
    'exception text': () => send(error: 'state: private'),
    'unreviewed module even in a matching frame': () =>
        send(module: 'private', trace: _frame.replaceFirst('auth', 'private')),
    'second frame': () => send(trace: '$_frame\nprivate'),
    'empty stack': () => send(trace: ''),
    'module mismatch': () => send(module: 'app'),
    'extra fields': () => send(info: [_id, 'private']),
    'no correlation': () => send(info: []),
    'non-random UUID format': () =>
        send(info: [_id.replaceFirst('4000', '1000')]),
    'trailing text': () => send(info: ['$_id\nprivate']),
    'debug printing': () => send(verbose: true),
  };
  for (final entry in invalid.entries) {
    test('blocks ${entry.key} before the SDK', () async {
      await expectLater(
        entry.value(),
        throwsA(
          isA<FormatException>().having(
            (e) => e.toString(),
            'sanitized',
            'FormatException: Invalid QA diagnostic',
          ),
        ),
      );
      expect(writes, 0);
    });
  }

  test('only immutable copies reach the SDK', () async {
    final info = [_id];
    final trace = StackTrace.fromString(_frame);
    await record(
      'state',
      trace,
      reason: 'auth',
      information: info,
      fatal: false,
      printDetails: false,
    );
    info[0] = 'private';
    expect(writes, 1);
    expect(sentInfo, [_id]);
    expect(() => sentInfo.add('private'), throwsUnsupportedError);
    expect(sentStack, isNot(same(trace)));
    expect(sentStack.toString(), _frame);
  });
}
