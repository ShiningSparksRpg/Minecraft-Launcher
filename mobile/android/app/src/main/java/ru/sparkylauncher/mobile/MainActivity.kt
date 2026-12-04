package ru.sparkylauncher.mobile

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.size
import ru.sparkylauncher.mobile.runtime.TouchKeys
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import ru.sparkylauncher.mobile.runtime.MojangMetadata
import ru.sparkylauncher.mobile.runtime.GraphicsProbe
import ru.sparkylauncher.mobile.runtime.NativeBridge
import ru.sparkylauncher.mobile.runtime.MobileMemoryBudget
import android.app.ActivityManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.Alignment
import androidx.compose.ui.input.pointer.pointerInput
import ru.sparkylauncher.mobile.runtime.LookInput
import ru.sparkylauncher.mobile.runtime.LookDelta
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

private val IceBlue = Color(0xFF69BFEA)
private val Ink = Color(0xFF19384E)
private val Muted = Color(0xFF607D91)
private val Pale = Color(0xFFEAF7FF)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            MaterialTheme(colorScheme = lightColorScheme(
                primary = IceBlue,
                onPrimary = Ink,
                background = Pale,
                surface = Color.White,
                onSurface = Ink
            )) {
                SparkyMobileHome()
            }
        }
    }
}

@Composable
private fun SparkyMobileHome() {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var checking by remember { mutableStateOf(false) }
    var report by remember { mutableStateOf("") }
    Surface(modifier = Modifier.fillMaxSize(), color = Pale) {
        Column(
            modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 24.dp, vertical = 32.dp),
            verticalArrangement = Arrangement.Center
        ) {
            Text("✦ SPARKY", color = Ink, fontSize = 34.sp, fontWeight = FontWeight.Bold)
            Text("LAUNCHER", color = IceBlue, fontSize = 14.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(8.dp))
            Text("Твой Minecraft. Твои приключения.", color = Muted, fontSize = 16.sp)
            Spacer(Modifier.height(28.dp))
            MobileFeatureCard("Серверы", "Скоро — избранные Minecraft-серверы и быстрый доступ")
            MobileFeatureCard("Аккаунт", "Скоро — единый аккаунт Sparky")
            MobileFeatureCard("Новости", "Скоро — обновления и события проекта")
            Spacer(Modifier.height(20.dp))
            Button(enabled = !checking, onClick = {
                checking = true
                scope.launch {
                    try {
                        report = withContext(Dispatchers.IO) {
                            val graphics = runCatching { GraphicsProbe.inspect() }.getOrElse { "Не удалось выполнить графическую проверку." }
                            val metadata = runCatching { MojangMetadata().resolve("1.21.11") }
                            val java = metadata.fold(
                                onSuccess = { "Minecraft " + it.id + ": Java " + it.javaMajor },
                                onFailure = { "Не удалось получить метаданные Minecraft." }
                            )
                            val info = ActivityManager.MemoryInfo()
                            (context.getSystemService(android.content.Context.ACTIVITY_SERVICE) as ActivityManager).getMemoryInfo(info)
                            val heap = MobileMemoryBudget.recommend(info.totalMem, info.availMem, info.lowMemory)
                            val memory = if (heap == null) "Недостаточно свободной памяти для игры."
                                else "Предварительный лимит JVM: " + heap + " МиБ."
                            java + "\n" + graphics + "\n" + NativeBridge.inspect() + "\n" + memory +
                                "\nИгровой JVM и транслятор графики ещё не подключены."
                        }
                    } finally {
                        checking = false
                    }
                }
            }) { Text(if (checking) "Проверка..." else "Проверить совместимость") }
            if (report.isNotEmpty()) {
                Text(report, color = Ink, fontSize = 13.sp)
            }
            Spacer(Modifier.height(12.dp))
            TouchLookPreview()
            TouchKeysPreview()
            Text(
                "Мобильная версия находится в разработке. Запуск Minecraft Java Edition пока не поддерживается.",
                color = Muted, fontSize = 12.sp
            )
            Spacer(Modifier.height(24.dp))
            Text("SPARKY MONITORING  ·  0.1.0", color = Muted, fontSize = 11.sp)
        }
    }
}

@Composable
private fun MobileFeatureCard(title: String, description: String) {
    Surface(
        modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
        shape = RoundedCornerShape(18.dp),
        color = Color.White,
        shadowElevation = 2.dp
    ) {
        Row(
            modifier = Modifier.padding(18.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column {
                Text(title, color = Ink, fontSize = 18.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(4.dp))
                Text(description, color = Muted, fontSize = 13.sp)
            }
        }
    }
}


@Composable
private fun TouchLookPreview() {
    var look by remember { mutableStateOf(LookDelta(0f, 0f)) }
    Text("Тест сенсорного управления", color = Ink, fontSize = 16.sp, fontWeight = FontWeight.Bold)
    Box(
        modifier = Modifier.fillMaxWidth().height(100.dp)
            .background(Color.White, RoundedCornerShape(16.dp))
            .pointerInput(Unit) {
                detectDragGestures(onDragEnd = { look = LookDelta(0f, 0f) },
                    onDragCancel = { look = LookDelta(0f, 0f) }) { change, amount ->
                    change.consume()
                    look = LookInput.map(amount.x, amount.y, size.width.toFloat(), size.height.toFloat())
                }
            },
        contentAlignment = Alignment.Center
    ) {
        Text("Проведи пальцем\nX: " + "%.2f".format(look.yaw) + "  Y: " + "%.2f".format(look.pitch),
            color = Muted, fontSize = 14.sp)
    }
}


@Composable
private fun TouchKeysPreview() {
    val keys = remember { TouchKeys() }
    var pressed by remember { mutableStateOf(setOf<Int>()) }
    Text("Тест кнопок движения", color = Ink, fontSize = 16.sp, fontWeight = FontWeight.Bold)
    Column(Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TouchTestButton("W", 87, keys, pressed) { pressed = it }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TouchTestButton("A", 65, keys, pressed) { pressed = it }
            TouchTestButton("S", 83, keys, pressed) { pressed = it }
            TouchTestButton("D", 68, keys, pressed) { pressed = it }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TouchTestButton("Прыжок", 32, keys, pressed) { pressed = it }
        }
    }
}

@Composable
private fun TouchTestButton(label: String, code: Int, keys: TouchKeys,
                            pressed: Set<Int>, update: (Set<Int>) -> Unit) {
    // All buttons share the same controller. A gesture cancellation releases
    // its key; snapshot state lives in the controller, not a stale UI closure.
    val latestUpdate by androidx.compose.runtime.rememberUpdatedState(update)
    Box(
        modifier = Modifier.padding(vertical = 3.dp).size(width = if (code == 32) 128.dp else 58.dp, height = 48.dp)
            .background(if (code in pressed) IceBlue else Color.White, RoundedCornerShape(12.dp))
            .pointerInput(code, keys) {
                detectTapGestures(onPress = {
                    keys.press(code, code)
                    latestUpdate(keys.activeCodes())
                    try {
                        tryAwaitRelease()
                    } finally {
                        keys.release(code)
                        latestUpdate(keys.activeCodes())
                    }
                })
            },
        contentAlignment = Alignment.Center
    ) {
        Text(label, color = Ink, fontSize = 14.sp, fontWeight = FontWeight.Bold)
    }
}
