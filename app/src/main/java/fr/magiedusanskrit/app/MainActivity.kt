package fr.magiedusanskrit.app

import android.os.Bundle
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.border
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.layout.ContentScale
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import kotlinx.coroutines.launch
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import java.util.Locale

private val Red=Color(0xFFB91F24)
private val Dark=Color(0xFF090B0E)
private val Gold=Color(0xFFD4A653)
private val Ivory=Color(0xFF090B0E)
private val Ink=Color(0xFFF0DDBB)
private val Muted=Color(0xFFB4A58C)
private val Panel=Color(0xFF17191D)
private val GoldSoft=Color(0xFF9B773E)
private data class Letter(val glyph:String,val roman:String,val group:String)
private val vowels=listOf("अ" to "a","आ" to "ā","इ" to "i","ई" to "ī","उ" to "u","ऊ" to "ū","ऋ" to "ṛ","ॠ" to "ṝ","ऌ" to "ḷ","ए" to "e","ऐ" to "ai","ओ" to "o","औ" to "au","अं" to "aṃ","अः" to "aḥ").map{Letter(it.first,it.second,"Voyelles")}
private val consonants=listOf(
 "Gutturales" to listOf("क" to "ka","ख" to "kha","ग" to "ga","घ" to "gha","ङ" to "ṅa"),
 "Palatales" to listOf("च" to "ca","छ" to "cha","ज" to "ja","झ" to "jha","ञ" to "ña"),
 "Rétroflexes" to listOf("ट" to "ṭa","ठ" to "ṭha","ड" to "ḍa","ढ" to "ḍha","ण" to "ṇa"),
 "Dentales" to listOf("त" to "ta","थ" to "tha","द" to "da","ध" to "dha","न" to "na"),
 "Labiales" to listOf("प" to "pa","फ" to "pha","ब" to "ba","भ" to "bha","म" to "ma"),
 "Autres" to listOf("य" to "ya","र" to "ra","ल" to "la","व" to "va","श" to "śa","ष" to "ṣa","स" to "sa","ह" to "ha")
).flatMap{g->g.second.map{Letter(it.first,it.second,g.first)}}
private val allLetters=vowels+consonants
private enum class Mode(val fr:String,val en:String){WATERMARK("Filigrane","Watermark"),DOTTED("Pointillés","Dotted"),STEPS("Étapes guidées","Guided steps"),FREE("Libre","Free"),REVEAL("Révélation","Reveal")}

class MainActivity:ComponentActivity(){
 private var tts:TextToSpeech?=null
 override fun onCreate(savedInstanceState:Bundle?){super.onCreate(savedInstanceState)
  tts=TextToSpeech(this){status->if(status==TextToSpeech.SUCCESS)tts?.setLanguage(Locale.forLanguageTag("hi-IN"))}
  window.statusBarColor=android.graphics.Color.rgb(40,21,27)
  window.navigationBarColor=android.graphics.Color.rgb(40,21,27)
  setContent{App(onSpeak={sound->tts?.speak(sound,TextToSpeech.QUEUE_FLUSH,null,"shakti")})}
 }
 override fun onDestroy(){tts?.shutdown();super.onDestroy()}
}

@Composable private fun App(onSpeak:(String)->Unit){
 var language by remember{mutableStateOf("fr")}
 var tab by remember{mutableIntStateOf(0)}
 val pagerState=rememberPagerState(initialPage=0,pageCount={4})
 val pagerScope=rememberCoroutineScope()
 LaunchedEffect(pagerState.currentPage){tab=pagerState.currentPage}
 var selected by remember{mutableStateOf(vowels.first())}
 var cardFlipped by remember{mutableStateOf(false)}
 var startWithRoman by remember{mutableStateOf(false)}
 var consonantTab by remember{mutableStateOf(false)}
 var mode by remember{mutableStateOf(Mode.WATERMARK)}
 var revealed by remember{mutableStateOf(false)}
 val strokes=remember{mutableStateListOf<List<Offset>>()}
 var practiced by remember{mutableIntStateOf(0)}
 var reviewIndex by remember{mutableIntStateOf(0)}
 var reviewMode by remember{mutableStateOf("glyph")}
 var reviewAnswer by remember{mutableStateOf("")}
 var reviewDirection by remember{mutableStateOf("write")}
 var reviewRevealed by remember{mutableStateOf(false)}
 val reviewLetter=allLetters[reviewIndex%allLetters.size]
 val tabs=if(language=="fr")listOf("Découvrir","Écrire","Réviser","Progrès")else listOf("Explore","Write","Review","Progress")
 MaterialTheme(colorScheme=darkColorScheme(primary=Red,secondary=Gold,background=Ivory,surface=Panel,onSurface=Ink)){
  Scaffold(containerColor=Ivory,topBar={
   Box(Modifier.fillMaxWidth().height(190.dp).background(Dark).statusBarsPadding()){
    Image(painterResource(id=R.drawable.shakti_portrait),contentDescription="Śakti",contentScale=ContentScale.Crop,alignment=Alignment.TopCenter,modifier=Modifier.fillMaxHeight().width(150.dp).align(Alignment.CenterStart))
    Box(Modifier.fillMaxSize().background(Brush.horizontalGradient(0f to Color.Transparent,0.28f to Dark.copy(alpha=.35f),0.48f to Dark,1f to Dark)))
    Column(Modifier.align(Alignment.CenterEnd).fillMaxWidth(.72f).padding(end=10.dp),horizontalAlignment=Alignment.CenterHorizontally){
     Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.End){Text("🇫🇷",Modifier.clickable{language="fr"}.padding(5.dp),color=if(language=="fr")Gold else Muted);Text("🇬🇧",Modifier.clickable{language="en"}.padding(5.dp),color=if(language=="en")Gold else Muted)}
     Text("शक्ति",fontSize=29.sp,color=Gold,fontWeight=FontWeight.Bold)
     Text("MAGIE DU SANSKRIT",color=Ink,fontWeight=FontWeight.Bold,letterSpacing=1.1.sp,fontSize=12.sp,textAlign=TextAlign.Center,modifier=Modifier.padding(top=3.dp))
     Text("Devanāgarī · apprendre en traçant",color=Muted,fontSize=9.sp,textAlign=TextAlign.Center,modifier=Modifier.padding(top=8.dp))
     Text("—  ॐ  —",color=Gold,fontSize=17.sp,modifier=Modifier.padding(top=4.dp))
    }
    Box(Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(1.dp).background(Gold))
   }
  },bottomBar={NavigationBar(containerColor=Dark){tabs.forEachIndexed{index,label->NavigationBarItem(selected=tab==index,onClick={tab=index;pagerScope.launch{pagerState.animateScrollToPage(index)}},icon={Icon(when(index){0->Icons.Default.AutoStories;1->Icons.Default.Create;2->Icons.Default.Style;else->Icons.Default.BarChart},null)},label={Text(label,fontSize=10.sp)},colors=NavigationBarItemDefaults.colors(selectedIconColor=Gold,selectedTextColor=Gold,unselectedIconColor=Color.LightGray,unselectedTextColor=Color.LightGray,indicatorColor=Color(0xFF75141A)))}}}){
   HorizontalPager(state=pagerState,modifier=Modifier.fillMaxSize().padding(it),beyondViewportPageCount=1,pageSpacing=0.dp){
    page->
    Column(Modifier.fillMaxSize().padding(horizontal=16.dp).verticalScroll(rememberScrollState())){
    when(page){
     0->{
      Spacer(Modifier.height(18.dp))
      Heading(if(language=="fr")"Explorer le devanāgarī" else "Explore Devanāgarī",if(language=="fr")"Des premiers signes à la lecture." else "From first signs to reading.")
      Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){FilterChip(selected=!consonantTab,onClick={consonantTab=false},label={Text(if(language=="fr")"Voyelles" else "Vowels")});FilterChip(selected=consonantTab,onClick={consonantTab=true},label={Text(if(language=="fr")"Consonnes" else "Consonants")})}
      Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.spacedBy(8.dp)){
       FilterChip(selected=!startWithRoman,onClick={startWithRoman=false;cardFlipped=false},label={Text("देवनागरी",fontSize=12.sp)})
       FilterChip(selected=startWithRoman,onClick={startWithRoman=true;cardFlipped=false},label={Text(if(language=="fr")"Écriture latine" else "Latin script",fontSize=12.sp)})
      }
      val letters=if(consonantTab)consonants else vowels
      LazyVerticalGrid(columns=GridCells.Fixed(4),modifier=Modifier.fillMaxWidth().height((((letters.size+3)/4*72)+(((letters.size+3)/4)-1)*6).dp),horizontalArrangement=Arrangement.spacedBy(6.dp),verticalArrangement=Arrangement.spacedBy(6.dp),userScrollEnabled=false){items(letters){letter->
       val isSelected=selected==letter
       val rotation by animateFloatAsState(if(isSelected&&cardFlipped)180f else 0f,animationSpec=tween(420),label="cardFlip")
       Card(onClick={if(selected==letter){cardFlipped=!cardFlipped}else{selected=letter;cardFlipped=true};onSpeak(letter.glyph)},modifier=Modifier.size(66.dp).graphicsLayer{rotationY=rotation;cameraDistance=12*density;if(rotation>90f)scaleX=-1f}.border(if(isSelected)2.dp else 1.dp,if(isSelected)Color(0xFFE12B25) else GoldSoft,CircleShape),shape=CircleShape,colors=CardDefaults.cardColors(containerColor=if(isSelected)Color(0xFF78151B) else Color(0xFF17191D))){
        Box(Modifier.fillMaxSize(),contentAlignment=Alignment.Center){Text(if(isSelected&&cardFlipped){if(startWithRoman)letter.glyph else letter.roman}else{if(startWithRoman)letter.roman else letter.glyph},fontSize=if(startWithRoman)18.sp else 23.sp,color=if(isSelected)Color(0xFFFFE7C3) else Ink,textAlign=TextAlign.Center)}
       }
      }}
      if(selected in letters){Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.End){IconButton(onClick={tab=1;pagerScope.launch{pagerState.animateScrollToPage(1)}}){Icon(Icons.Default.Create,contentDescription="Écrire",tint=Red)}}}

     }
     1->{
      Heading(if(language=="fr")"Atelier d’écriture" else "Writing studio",if(language=="fr")"Trace les caractères avec ton doigt." else "Trace each character with your finger.")
      Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(5.dp)){Mode.values().forEach{m->FilterChip(selected=mode==m,onClick={mode=m;revealed=false},label={Text(if(language=="fr")m.fr else m.en,fontSize=10.sp)})}}
      Text(selected.glyph+"   ·   "+selected.roman,fontSize=34.sp,color=Red,fontWeight=FontWeight.Bold)
      Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(6.dp)){allLetters.forEach{letter->FilterChip(selected=letter==selected,onClick={selected=letter;strokes.clear();revealed=false},label={Text(letter.glyph+" "+letter.roman,fontSize=12.sp)})}}
      Canvas(Modifier.fillMaxWidth().height(190.dp).clip(RoundedCornerShape(18.dp)).background(Color(0xFFFFFDF9)).pointerInput(mode,selected){detectDragGestures(onDragStart={point->strokes.add(listOf(point))},onDrag={change,_->change.consume();if(strokes.isNotEmpty())strokes[strokes.lastIndex]=strokes.last()+change.position})}){
       val paint=android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply{color=android.graphics.Color.argb(55,157,36,53);textAlign=android.graphics.Paint.Align.CENTER;textSize=size.height*.58f;style=if(mode==Mode.DOTTED)android.graphics.Paint.Style.STROKE else android.graphics.Paint.Style.FILL;pathEffect=if(mode==Mode.DOTTED)android.graphics.DashPathEffect(floatArrayOf(5f,7f),0f)else null}
       if(mode!=Mode.FREE&&(mode!=Mode.REVEAL||revealed))drawContext.canvas.nativeCanvas.drawText(selected.glyph,size.width/2,size.height*.68f,paint)
       drawLine(Gold.copy(alpha=.35f),Offset(12f,size.height*.8f),Offset(size.width-12f,size.height*.8f))
       strokes.forEach{points->if(points.size>1){val path=Path().apply{moveTo(points.first().x,points.first().y);points.drop(1).forEach{lineTo(it.x,it.y)}};drawPath(path,Red,style=Stroke(width=5f))}else if(points.isNotEmpty())drawCircle(Red,3f,points.first())}
      }
      Row(horizontalArrangement=Arrangement.spacedBy(7.dp)){OutlinedButton(onClick={if(strokes.isNotEmpty())strokes.removeAt(strokes.lastIndex)}){Text(if(language=="fr")"Annuler" else "Undo")};OutlinedButton(onClick={strokes.clear();revealed=false}){Text(if(language=="fr")"Effacer" else "Clear")};Button(onClick={revealed=true}){Text(if(language=="fr")"Révéler" else "Reveal")}}
      if(revealed)InfoCard(if(language=="fr")"Comparer" else "Compare",selected.glyph+" · "+selected.roman)
      Button(onClick={practiced++;strokes.clear();revealed=false;selected=allLetters[(allLetters.indexOf(selected)+1)%allLetters.size]},modifier=Modifier.fillMaxWidth()){Text(if(language=="fr")"Caractère suivant" else "Next character")}
     }

     2->{
      Heading(if(language=="fr")"Réviser à l’aveugle" else "Blind review",if(language=="fr")"Retrouve la lettre sans regarder la solution." else "Recall the letter without seeing the answer.")
      Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(6.dp)){listOf("glyph","roman","sound").forEach{m->FilterChip(selected=reviewMode==m,onClick={reviewMode=m;reviewRevealed=false;reviewAnswer=""},label={Text(when(m){"glyph"->"देवनागरी";"roman"->if(language=="fr")"Écriture latine" else "Latin script";else->if(language=="fr")"Son" else "Sound"})})}}
      Row(horizontalArrangement=Arrangement.spacedBy(6.dp)){FilterChip(selected=reviewDirection=="write",onClick={reviewDirection="write";reviewRevealed=false;reviewAnswer=""},label={Text(if(language=="fr")"Écrire" else "Write")});FilterChip(selected=reviewDirection=="speak",onClick={reviewDirection="speak";reviewRevealed=false;reviewAnswer=""},label={Text(if(language=="fr")"Prononcer" else "Speak")})}
      Card(Modifier.fillMaxWidth().padding(vertical=10.dp),colors=CardDefaults.cardColors(containerColor=Color.White,contentColor=Color(0xFF211A18))){CompositionLocalProvider(LocalContentColor provides Color(0xFF211A18)){Column(Modifier.fillMaxWidth().padding(20.dp),horizontalAlignment=Alignment.CenterHorizontally){
       Text(if(reviewMode=="glyph")reviewLetter.glyph else if(reviewMode=="roman")reviewLetter.roman else "♫",fontSize=if(reviewMode=="glyph")72.sp else 42.sp,color=Red)
       if(reviewMode=="sound")Button(onClick={onSpeak(reviewLetter.glyph)}){Icon(Icons.Default.PlayArrow,null);Text(if(language=="fr")"Écouter le son" else "Play sound")}
       if(!reviewRevealed){if(reviewDirection=="write"){
        OutlinedTextField(value=reviewAnswer,onValueChange={reviewAnswer=it},label={Text(if(language=="fr")"Ta réponse (écriture latine ou devanāgarī)" else "Your answer (Latin script or Devanāgarī)")},modifier=Modifier.fillMaxWidth(),textStyle=MaterialTheme.typography.bodyLarge.copy(color=Color(0xFF211A18)))
        val expected=if(reviewMode=="glyph")reviewLetter.roman else reviewLetter.glyph
        val normalized=reviewAnswer.trim().lowercase()
        val target=expected.trim().lowercase()
        val isCorrect=normalized==target
        val isPartial=normalized.isNotEmpty() && target.startsWith(normalized)
        if(normalized.isNotEmpty())Text(if(isCorrect){if(language=="fr")"Bien joué !" else "Well done!"}else if(isPartial){if(language=="fr")"Continue…" else "Keep going…"}else{if(language=="fr")"Essaie encore" else "Try again"},color=if(isCorrect)Color(0xFF247A4B) else if(isPartial)Color(0xFF8A6A28) else Color(0xFF9A4B3F),fontSize=14.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.padding(top=8.dp))
       }else Text(if(language=="fr")"Prononce à voix haute, puis révèle la solution pour t'autoévaluer." else "Say it aloud, then reveal the answer to self-assess.")
       Button(onClick={reviewRevealed=true},modifier=Modifier.fillMaxWidth()){Text(if(language=="fr")"Révéler la réponse" else "Reveal answer")}}
       else{Text(reviewLetter.glyph+" · "+reviewLetter.roman,fontSize=30.sp,color=Red);Text(if(language=="fr")"Compare ta réponse et évalue-toi." else "Compare your answer and self-assess.")}
       Button(onClick={reviewIndex=(reviewIndex+1..reviewIndex+allLetters.size).random();reviewRevealed=false;reviewAnswer=""},modifier=Modifier.fillMaxWidth()){Text(if(language=="fr")"Fiche suivante (aléatoire)" else "Next random card")}
      }}}
     }
else->{
      Heading(if(language=="fr")"Ton parcours" else "Your progress",if(language=="fr")"Chaque caractère compte." else "Every character counts.")
      InfoCard(if(language=="fr")"Caractères travaillés" else "Characters practised",practiced.toString())
      InfoCard("Version","0.2 · refonte et révision")
      Text(if(language=="fr")"La progression et les exercices seront enrichis dans les prochaines versions." else "Progress and exercises will be expanded in future versions.",color=Muted)
     }
    }
   }
   }
  }
 }
}
@Composable private fun Heading(title:String,subtitle:String){Text(title,fontSize=24.sp,fontWeight=FontWeight.Bold,color=Ink);Text(subtitle,fontSize=13.sp,color=Muted,modifier=Modifier.padding(top=4.dp,bottom=15.dp))}
@Composable private fun InfoCard(title:String,body:String){Card(Modifier.fillMaxWidth().padding(vertical=7.dp).border(1.dp,GoldSoft,RoundedCornerShape(14.dp)),shape=RoundedCornerShape(14.dp),colors=CardDefaults.cardColors(containerColor=Panel)){Column(Modifier.padding(15.dp)){Text(title,color=Gold,fontSize=11.sp,fontWeight=FontWeight.Bold);Text(body,color=Ink,fontSize=14.sp,modifier=Modifier.padding(top=4.dp))}}}
