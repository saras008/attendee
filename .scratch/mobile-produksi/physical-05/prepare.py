from pathlib import Path
import subprocess, sys, shutil
root=Path(__file__).resolve().parents[3]/'mobile'
target=Path(sys.argv[1]).resolve()
subprocess.run([sys.executable,'scripts/clean_source.py',str(target)],cwd=root,check=True)
def edit(file,old,new):
    p=target/file
    s=p.read_text()
    assert s.count(old)==1, old
    p.write_text(s.replace(old,new))
shutil.copy(Path(__file__).with_name('main.dart'),target/'lib/main.dart')
edit('android/app/build.gradle.kts','-> ".staging"','-> ".physical05"')
edit('android/app/build.gradle.kts','"GRM attendance"','"Uji 05"')
edit('android/app/src/debug/AndroidManifest.xml','android.permission.INTERNET"/>','android.permission.INTERNET" tools:node="remove"/>')
base='src/main/kotlin/com/smartattendance/employee/'
edit('android/app/'+base+'MainActivity.kt','        super.configureFlutterEngine(flutterEngine)','''        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger,"physical05").setMethodCallHandler { call, result ->
            if (call.method == "record") {
                openFileOutput("physical05.txt", MODE_APPEND).use {
                    it.write(("${System.currentTimeMillis()} ${call.arguments}\\n").toByteArray())
                }
                result.success(null)
            } else result.notImplemented()
        }''')
file='packages/installation/android/'+base+'CheckoutReceiver.kt'
edit(file,'        val alarms = CheckoutAlarms(context)','''        val alarms = CheckoutAlarms(context)
        if (intent.action == Intent.ACTION_BOOT_COMPLETED) {
            context.openFileOutput("physical05.txt", Context.MODE_APPEND).use {
                it.write(("${System.currentTimeMillis()} boot\\n").toByteArray())
            }
        }''')
edit(file,'            notices.notify(notificationId, notification)','''            notices.notify(notificationId, notification)
            val saver=context.getSystemService(android.os.PowerManager::class.java).isPowerSaveMode
            context.openFileOutput("physical05.txt", Context.MODE_APPEND).use {
                it.write(("$now offset=${times[i]} delayMs=${now-trigger(i)} saver=$saver\\n").toByteArray())
            }''')
(target/'SOURCE.sha256').unlink()
