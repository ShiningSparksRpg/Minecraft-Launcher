package ru.sparkylauncher.mobile

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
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
import androidx.compose.ui.Alignment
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
                            val graphics = GraphicsProbe.inspect()
                            val metadata = runCatching { MojangMetadata().resolve("1.21.11") }
                            val java = metadata.fold(
                                onSuccess = { "Minecraft " + it.id + ": Java " + it.javaMajor },
                                onFailure = { "Не удалось получить метаданные Minecraft." }
                            )
                            java + "\n" + graphics + "\nИгровой JVM и транслятор графики ещё не подключены."
                        }
                    } finally {
                        checking = false
                    }
                }
            }) { Text(if (checking) "Проверка..." else "Проверить совместимость") }
            if (report.isNotEmpty()) {
                Text(report, color = Ink, fontSize = 13.sp)
            }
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
