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
 var selectedStotra by remember{mutableIntStateOf(-1)}
 val pagerState=rememberPagerState(initialPage=0,pageCount={5})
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
 val tabs=if(language=="fr")listOf("Découvrir","Écrire","Réviser","Progrès","J’ai Ma...")else listOf("Explore","Write","Review","Progress","Jai Ma...")
 MaterialTheme(colorScheme=darkColorScheme(primary=Red,secondary=Gold,background=Ivory,surface=Panel,onSurface=Ink)){
  Scaffold(containerColor=Ivory,topBar={
   Box(Modifier.fillMaxWidth().height(190.dp).background(Dark).statusBarsPadding()){
    Image(painterResource(id=R.drawable.shakti_portrait),contentDescription="Śakti",contentScale=ContentScale.Crop,alignment=Alignment.TopCenter,modifier=Modifier.fillMaxHeight().width(150.dp).align(Alignment.CenterStart))
    Box(Modifier.fillMaxSize().background(Brush.horizontalGradient(0f to Color.Transparent,0.28f to Dark.copy(alpha=.35f),0.48f to Dark,1f to Dark)))
    Column(Modifier.align(Alignment.CenterEnd).fillMaxWidth(.72f).padding(end=10.dp),horizontalAlignment=Alignment.CenterHorizontally){
     Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.End){Text("🇫🇷",Modifier.clickable{language="fr"}.padding(5.dp),color=if(language=="fr")Gold else Muted);Text("🇬🇧",Modifier.clickable{language="en"}.padding(5.dp),color=if(language=="en")Gold else Muted)}
     Text("शक्ति",fontSize=29.sp,color=Gold,fontWeight=FontWeight.Bold)
     Text("MAGIE DU SANSKRIT",color=Ink,fontWeight=FontWeight.Bold,letterSpacing=1.1.sp,fontSize=12.sp,textAlign=TextAlign.Center,modifier=Modifier.padding(top=3.dp))
     Text("योगश्चित्तवृत्तिनिरोधः ॥१.२॥",color=Gold,fontSize=13.sp,fontWeight=FontWeight.Medium,textAlign=TextAlign.Center,modifier=Modifier.padding(top=8.dp))
     Text("—  ॐ  —",color=Gold,fontSize=17.sp,modifier=Modifier.padding(top=4.dp))
    }
    Box(Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(1.dp).background(Gold))
   }
  },bottomBar={NavigationBar(containerColor=Dark){tabs.forEachIndexed{index,label->NavigationBarItem(selected=tab==index,onClick={tab=index;pagerScope.launch{pagerState.animateScrollToPage(index)}},icon={if(index==4) TridentMark() else Icon(when(index){0->Icons.Default.AutoStories;1->Icons.Default.Create;2->Icons.Default.Style;3->Icons.Default.BarChart;else->Icons.Default.AutoStories},null)},label={Text(label,fontSize=10.sp)},colors=NavigationBarItemDefaults.colors(selectedIconColor=Gold,selectedTextColor=Gold,unselectedIconColor=Color.LightGray,unselectedTextColor=Color.LightGray,indicatorColor=Color(0xFF75141A)))}}}){
   HorizontalPager(state=pagerState,modifier=Modifier.fillMaxSize().padding(it),beyondViewportPageCount=1,pageSpacing=0.dp){
    page->
    Column(Modifier.fillMaxSize().padding(horizontal=16.dp).verticalScroll(rememberScrollState())){
    if(page!=0) Spacer(Modifier.height(18.dp))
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
      Text(selected.glyph+"   ·   "+selected.roman,fontSize=34.sp,color=Gold,fontWeight=FontWeight.Bold)
      Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(6.dp)){allLetters.forEach{letter->FilterChip(selected=letter==selected,onClick={selected=letter;strokes.clear();revealed=false},label={Text(letter.glyph+" "+letter.roman,fontSize=12.sp)})}}
      Canvas(Modifier.fillMaxWidth().height(190.dp).clip(RoundedCornerShape(18.dp)).background(Color(0xFF24262A)).border(1.dp,GoldSoft,RoundedCornerShape(18.dp)).pointerInput(mode,selected){detectDragGestures(onDragStart={point->strokes.add(listOf(point))},onDrag={change,_->change.consume();if(strokes.isNotEmpty())strokes[strokes.lastIndex]=strokes.last()+change.position})}){
       val paint=android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply{color=android.graphics.Color.argb(105,240,221,187);textAlign=android.graphics.Paint.Align.CENTER;textSize=size.height*.58f;style=if(mode==Mode.DOTTED)android.graphics.Paint.Style.STROKE else android.graphics.Paint.Style.FILL;pathEffect=if(mode==Mode.DOTTED)android.graphics.DashPathEffect(floatArrayOf(5f,7f),0f)else null}
       if(mode!=Mode.FREE&&(mode!=Mode.REVEAL||revealed))drawContext.canvas.nativeCanvas.drawText(selected.glyph,size.width/2,size.height*.68f,paint)
       drawLine(Gold.copy(alpha=.35f),Offset(12f,size.height*.8f),Offset(size.width-12f,size.height*.8f))
       strokes.forEach{points->if(points.size>1){val path=Path().apply{moveTo(points.first().x,points.first().y);points.drop(1).forEach{lineTo(it.x,it.y)}};drawPath(path,Gold,style=Stroke(width=5f))}else if(points.isNotEmpty())drawCircle(Gold,3f,points.first())}
      }
      Row(horizontalArrangement=Arrangement.spacedBy(7.dp)){OutlinedButton(onClick={if(strokes.isNotEmpty())strokes.removeAt(strokes.lastIndex)}){Text(if(language=="fr")"Annuler" else "Undo")};OutlinedButton(onClick={strokes.clear();revealed=false}){Text(if(language=="fr")"Effacer" else "Clear")};Button(onClick={revealed=true}){Text(if(language=="fr")"Révéler" else "Reveal")}}
      if(revealed)InfoCard(if(language=="fr")"Comparer" else "Compare",selected.glyph+" · "+selected.roman)
      Button(onClick={practiced++;strokes.clear();revealed=false;selected=allLetters[(allLetters.indexOf(selected)+1)%allLetters.size]},modifier=Modifier.fillMaxWidth()){Text(if(language=="fr")"Caractère suivant" else "Next character")}
     }

     2->{
      Heading(if(language=="fr")"Réviser à l’aveugle" else "Blind review",if(language=="fr")"Retrouve la lettre sans regarder la solution." else "Recall the letter without seeing the answer.")
      Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),horizontalArrangement=Arrangement.spacedBy(6.dp)){listOf("glyph","roman","sound").forEach{m->FilterChip(selected=reviewMode==m,onClick={reviewMode=m;reviewRevealed=false;reviewAnswer=""},label={Text(when(m){"glyph"->"देवनागरी";"roman"->if(language=="fr")"Écriture latine" else "Latin script";else->if(language=="fr")"Son" else "Sound"})})}}
      Row(horizontalArrangement=Arrangement.spacedBy(6.dp)){FilterChip(selected=reviewDirection=="write",onClick={reviewDirection="write";reviewRevealed=false;reviewAnswer=""},label={Text(if(language=="fr")"Écrire" else "Write")});FilterChip(selected=reviewDirection=="speak",onClick={reviewDirection="speak";reviewRevealed=false;reviewAnswer=""},label={Text(if(language=="fr")"Prononcer" else "Speak")})}
      Card(Modifier.fillMaxWidth().padding(vertical=10.dp).border(1.dp,GoldSoft,RoundedCornerShape(16.dp)),shape=RoundedCornerShape(16.dp),colors=CardDefaults.cardColors(containerColor=Color(0xFF24262A),contentColor=Ink)){CompositionLocalProvider(LocalContentColor provides Ink){Column(Modifier.fillMaxWidth().padding(20.dp),horizontalAlignment=Alignment.CenterHorizontally){
       Text(if(reviewMode=="glyph")reviewLetter.glyph else if(reviewMode=="roman")reviewLetter.roman else "♫",fontSize=if(reviewMode=="glyph")72.sp else 42.sp,color=Gold)
       if(reviewMode=="sound")Button(onClick={onSpeak(reviewLetter.glyph)}){Icon(Icons.Default.PlayArrow,null);Text(if(language=="fr")"Écouter le son" else "Play sound")}
       if(!reviewRevealed){if(reviewDirection=="write"){
        OutlinedTextField(value=reviewAnswer,onValueChange={reviewAnswer=it},label={Text(if(language=="fr")"Ta réponse (écriture latine ou devanāgarī)" else "Your answer (Latin script or Devanāgarī)")},modifier=Modifier.fillMaxWidth(),textStyle=MaterialTheme.typography.bodyLarge.copy(color=Ink),colors=OutlinedTextFieldDefaults.colors(focusedTextColor=Ink,unfocusedTextColor=Ink,focusedLabelColor=Gold,unfocusedLabelColor=Muted,focusedBorderColor=Gold,unfocusedBorderColor=GoldSoft,cursorColor=Gold,focusedContainerColor=Color(0xFF24262A),unfocusedContainerColor=Color(0xFF24262A)))
        val expected=if(reviewMode=="glyph")reviewLetter.roman else reviewLetter.glyph
        val normalized=reviewAnswer.trim().lowercase()
        val target=expected.trim().lowercase()
        val isCorrect=normalized==target
        if(normalized.isNotEmpty())Text(if(isCorrect){if(language=="fr")"Bien joué !" else "Well done!"}else{if(language=="fr")"Essaie encore" else "Try again"},color=if(isCorrect)Color(0xFF247A4B) else Color(0xFF9A4B3F),fontSize=14.sp,fontWeight=FontWeight.SemiBold,modifier=Modifier.padding(top=8.dp))
       }else Text(if(language=="fr")"Prononce à voix haute, puis révèle la solution pour t'autoévaluer." else "Say it aloud, then reveal the answer to self-assess.")
       Button(onClick={reviewRevealed=true},modifier=Modifier.fillMaxWidth()){Text(if(language=="fr")"Révéler la réponse" else "Reveal answer")}}
       else{Text(reviewLetter.glyph+" · "+reviewLetter.roman,fontSize=30.sp,color=Gold);Text(if(language=="fr")"Compare ta réponse et évalue-toi." else "Compare your answer and self-assess.")}
       Button(onClick={reviewIndex=(reviewIndex+1..reviewIndex+allLetters.size).random();reviewRevealed=false;reviewAnswer=""},modifier=Modifier.fillMaxWidth()){Text(if(language=="fr")"Fiche suivante (aléatoire)" else "Next random card")}
      }}}
     }
     3->{
      Box(Modifier.fillMaxWidth().height(225.dp).clip(RoundedCornerShape(18.dp))){
       Image(painterResource(id=R.drawable.babaji_meditation_photo),contentDescription="Bābājī en méditation dans l’Himalaya",contentScale=ContentScale.Crop,modifier=Modifier.fillMaxSize())
       Box(Modifier.fillMaxSize().background(Brush.verticalGradient(0f to Color.Transparent,0.48f to Color.Transparent,1f to Dark.copy(alpha=.78f))))
       Column(Modifier.align(Alignment.BottomStart).padding(16.dp)){
        Text(if(language=="fr")"Ton parcours" else "Your progress",fontSize=25.sp,fontWeight=FontWeight.Bold,color=Gold)
        Text(if(language=="fr")"Chaque caractère compte." else "Every character counts.",fontSize=13.sp,color=Ink)
       }
      }
      InfoCard(if(language=="fr")"Caractères travaillés" else "Characters practised",practiced.toString())
      InfoCard("Version","0.6 · interface harmonisée")
      Text(if(language=="fr")"La progression et les exercices seront enrichis dans les prochaines versions." else "Progress and exercises will be expanded in future versions.",color=Muted)
     }
     4->{
      if(selectedStotra<0){
       Box(Modifier.fillMaxWidth().height(220.dp).clip(RoundedCornerShape(18.dp))){
        Image(painterResource(id=R.drawable.durga_tiger_photo),contentDescription="Mā Durgā avec son tigre",contentScale=ContentScale.Crop,modifier=Modifier.fillMaxSize())
        Box(Modifier.fillMaxSize().background(Brush.verticalGradient(0f to Color.Transparent,0.5f to Color.Transparent,1f to Dark.copy(alpha=.78f))))
        Column(Modifier.align(Alignment.BottomStart).padding(16.dp)){
         Text("J’ai Ma...",fontSize=27.sp,fontWeight=FontWeight.Bold,color=Gold)
         Text(if(language=="fr")"Textes traditionnels de la Durgā Saptashatī." else "Traditional texts from the Durgā Saptashatī.",fontSize=13.sp,color=Ink)
        }
       }
       val names=listOf("Durgā Saptaślokī","Siddha Kunjikā Stotram","Devī Kavacham","Kīlaka Stotram","Argalā Stotram")
       names.forEachIndexed{index,name->
        Card(Modifier.fillMaxWidth().padding(vertical=6.dp).clickable{selectedStotra=index},shape=RoundedCornerShape(14.dp),colors=CardDefaults.cardColors(containerColor=Panel)){
         Row(Modifier.fillMaxWidth().padding(16.dp),verticalAlignment=Alignment.CenterVertically){
          TridentMark(Modifier.padding(end=14.dp),size=28.dp)
          Column(Modifier.weight(1f)){Text(name,color=Ink,fontSize=16.sp,fontWeight=FontWeight.SemiBold);Text(if(language=="fr")"Lire le texte sanskrit" else "Read Sanskrit text",color=Muted,fontSize=12.sp)}
          Icon(Icons.Default.ChevronRight,null,tint=Gold)
         }
        }
       }
      }else{
       val names=listOf("Durgā Saptaślokī","Siddha Kunjikā Stotram","Devī Kavacham","Kīlaka Stotram","Argalā Stotram")
       Row(verticalAlignment=Alignment.CenterVertically){IconButton(onClick={selectedStotra=-1}){Icon(Icons.Default.ArrowBack,null,tint=Gold)};Text(names[selectedStotra],color=Gold,fontSize=20.sp,fontWeight=FontWeight.Bold)}
       if(selectedStotra==0){
        StotraVerse("शिव उवाच ।","śiva uvāca |")
        StotraVerse("देवि त्वं भक्तसुलभे सर्वकार्यविधायिनि । कलौ हि कार्यसिद्ध्यर्थमुपायं ब्रूहि यत्नतः ॥","devī tvaṃ bhaktasulabhe sarvakāryavidhāyinī | kalau hi kāryasiddhyarthamupāyaṃ brūhi yatnataḥ ||")
        StotraVerse("देव्युवाच । शृणु देव प्रवक्ष्यामि कलौ सर्वेष्टसाधनम् । मया तवैव स्नेहेनाप्यम्बास्तुतिः प्रकाश्यते ॥","devyuvāca | śṛṇu deva pravakṣyāmi kalau sarveṣṭasādhanam | mayā tavaiva snehēnāpyambāstutiḥ prakāśyate ||")
        StotraVerse("अस्य श्रीदुर्गासप्तश्लोकीस्तोत्रमन्त्रस्य नारायण ऋषिः । अनुष्टुप् छन्दः श्रीमहाकालीमहालक्ष्मीमहासरस्वत्यो देवताः । श्रीदुर्गाप्रीत्यर्थं सप्तश्लोकीदुर्गापाठे विनियोगः ॥","asya śrīdurgāsaptaślōkīstōtramantrasya nārāyaṇa ṛṣiḥ | anuṣṭup chandaḥ śrīmahākālīmahālakṣmīmahāsarasvatyo devatāḥ | śrīdurgāprītyarthaṃ saptaślōkīdurgāpāṭhe viniyogaḥ ||")
        StotraVerse("ज्ञानिनामपि चेतांसि देवी भगवती हि सा । बलादाकृष्य मोहाय महामाया प्रयच्छति ॥ १ ॥","jñānināmapi cetāṃsi devī bhagavatī hi sā | balādākṛṣya mohāya mahāmāyā prayacchati || 1 ||")
        StotraVerse("दुर्गे स्मृता हरसि भीतिमशेषजन्तोः । स्वस्थैः स्मृता मतिमतीव शुभां ददासि । दारिद्र्यदुःखभयहारिणि का त्वदन्या सर्वोपकारकरणाय सदाऽऽर्द्रचित्ता ॥ २ ॥","durge smṛtā harasi bhītim aśeṣajantoḥ | svasthaiḥ smṛtā matimatīva śubhāṃ dadāsi | dāridryaduḥkhabhayahāriṇi kā tvadanyā sarvopakārakaraṇāya sadārdra-cittā || 2 ||")
        StotraVerse("सर्वमङ्गलमाङ्गल्ये शिवे सर्वार्थसाधिके । शरण्ये त्र्यम्बके गौरि नारायणि नमोऽस्तु ते ॥ ३ ॥","sarvamaṅgalamāṅgalye śive sarvārthasādhike | śaraṇye tryambake gauri nārāyaṇi namo'stu te || 3 ||")
        StotraVerse("शरणागतदीनार्तपरित्राणपरायणे । सर्वस्यार्तिहरे देवि नारायणि नमोऽस्तु ते ॥ ४ ॥","śaraṇāgatadīnārtaparitrāṇaparāyaṇe | sarvasyārtihare devi nārāyaṇi namo'stu te || 4 ||")
        StotraVerse("सर्वस्वरूपे सर्वेशे सर्वशक्तिसमन्विते । भयॆभ्यस्त्राहि नो देवि दुर्गे देवि नमोऽस्तु ते ॥ ५ ॥","sarvasvarūpe sarveśe sarvaśaktisamanvite | bhayebhyas trāhi no devi durge devi namo'stu te || 5 ||")
        StotraVerse("रोगानशेषानपहंसि तुष्टा रुष्टा तु कामान् सकलानभीष्टान् । त्वामाश्रितानां न विपन्नराणां त्वामाश्रिता ह्याश्रयतां प्रयान्ति ॥ ६ ॥","rogānaśeṣānapahaṃsi tuṣṭā ruṣṭā tu kāmān sakalānabhīṣṭān | tvāmāśritānāṃ na vipannarāṇāṃ tvāmāśritā hyāśrayatāṃ prayānti || 6 ||")
        StotraVerse("सर्वाबाधाप्रशमनं त्रैलोक्यस्याखिलेश्वरि । एवमेव त्वया कार्यमस्मद्वैरिविनाशनम् ॥ ७ ॥","sarvabādhāpraśamanaṃ trailokyasyākhileśvari | evameva tvayā kāryamasmadvairivināśanam || 7 ||")
        StotraVerse("इति श्रीदुर्गासप्तश्लोकी सम्पूर्णा ।","iti śrīdurgāsaptaślōkī sampūrṇā |")
       }else if(selectedStotra==1){
        StotraVerse("श्री गणेशाय नमः ।","śrī gaṇeśāya namaḥ |")
        StotraVerse("ॐ अस्य श्रीकुञ्जिकास्तोत्रमन्त्रस्य सदाशिव ऋषिः, अनुष्टुप् छन्दः, श्रीत्रिगुणात्मिका देवता, ॐ ऐं बीजं, ॐ ह्रीं शक्तिः, ॐ क्लीं कीलकम्, मम सर्वाभीष्टसिद्ध्यर्थे जपे विनियोगः ।","oṃ asya śrīkuñjikāstotramantrasya sadāśiva ṛṣiḥ, anuṣṭup chandaḥ, śrītriguṇātmikā devatā, oṃ aiṃ bījaṃ, oṃ hrīṃ śaktiḥ, oṃ klīṃ kīlakam, mama sarvābhīṣṭasiddhyarthe jape viniyogaḥ |")
        StotraVerse("शिव उवाच ।","śiva uvāca |")
        StotraVerse("शृणु देवि प्रवक्ष्यामि कुञ्जिकास्तोत्रमुत्तमम् । येन मन्त्रप्रभावेण चण्डीजापः शुभो भवेत् ॥ १॥","śṛṇu devi pravakṣyāmi kuñjikāstotram uttamam | yena mantraprabhāveṇa caṇḍījāpaḥ śubho bhavet || 1 ||")
        StotraVerse("न कवचं नार्गलास्तोत्रं कीलकं न रहस्यकम् । न सूक्तं नापि ध्यानं च न न्यासो न च वार्चनम् ॥ २॥","na kavacaṃ nārgalāstotraṃ kīlakaṃ na rahasyakam | na sūktaṃ nāpi dhyānaṃ ca na nyāso na ca vārcanam || 2 ||")
        StotraVerse("कुञ्जिकापाठमात्रेण दुर्गापाठफलं लभेत् । अति गुह्यतरं देवि देवानामपि दुर्लभम् ॥ ३॥","kuñjikāpāṭhamātreṇa durgāpāṭhaphalaṃ labhet | ati guhyataraṃ devi devānāmapi durlabham || 3 ||")
        StotraVerse("गोपनीयं प्रयत्नेन स्वयोनिरिव पार्वति । मारणं मोहनं वश्यं स्तम्भनोच्चाटनादिकम् । पाठमात्रेण संसिद्ध्येत् कुञ्जिकास्तोत्रमुत्तमम् ॥ ४॥","gopanīyaṃ prayatnena svayoniriva pārvati | māraṇaṃ mohanaṃ vaśyaṃ stambhanoccāṭanādikam | pāṭhamātreṇa saṃsiddhyet kuñjikāstotram uttamam || 4 ||")
        StotraVerse("अथ मन्त्रः । ॐ ऐं ह्रीं क्लीं चामुण्डायै विच्चे । ॐ ग्लौं हुं क्लीं जूं सः ज्वालय ज्वालय ज्वल ज्वल प्रज्वल प्रज्वल ऐं ह्रीं क्लीं चामुण्डायै विच्चे ज्वल हं सं लं क्षं फट् स्वाहा ॥ ५॥","atha mantraḥ | oṃ aiṃ hrīṃ klīṃ cāmuṇḍāyai vicce | oṃ glauṃ huṃ klīṃ jūṃ saḥ jvālaya jvālaya jvala jvala prajvala prajvala aiṃ hrīṃ klīṃ cāmuṇḍāyai vicce jvala haṃ saṃ laṃ kṣaṃ phaṭ svāhā || 5 ||")
        StotraVerse("नमस्ते रुद्ररूपिण्यै नमस्ते मधुमर्दिनि । नमः कैटभहारिण्यै नमस्ते महिषार्दिनि ॥ ६॥","namaste rudrarūpiṇyai namaste madhumardini | namaḥ kaiṭabhahāriṇyai namaste mahiṣārdini || 6 ||")
        StotraVerse("नमस्ते शुम्भहन्त्र्यै च निशुम्भासुरघातिनि । जाग्रतं हि महादेवि जपं सिद्धं कुरुष्व मे ॥ ७॥","namaste śumbhahantryai ca niśumbhāsuraghātini | jāgrataṃ hi mahādevi japaṃ siddhaṃ kuruṣva me || 7 ||")
        StotraVerse("ऐङ्कारी सृष्टिरूपायै ह्रीङ्कारी प्रतिपालिका । क्लीङ्कारी कामरूपिण्यै बीजरूपे नमोऽस्तु ते ॥ ८॥","aiṃkārī sṛṣṭirūpāyai hrīṃkārī pratipālikā | klīṃkārī kāmarūpiṇyai bījarūpe namo'stu te || 8 ||")
        StotraVerse("चामुण्डा चण्डघाती च यैकारी वरदायिनी । विच्चे चाभयदा नित्यं नमस्ते मन्त्ररूपिणि ॥ ९॥","cāmuṇḍā caṇḍaghātī ca yaikārī varadāyinī | vicce cābhayadā nityaṃ namaste mantrarūpiṇi || 9 ||")
        StotraVerse("धां धीं धूं धूर्जटेः पत्नी वां वीं वूं वागधीश्वरी । क्रां क्रीं क्रूं कालिका देवि शां शीं शूं मे शुभं कुरु ॥ १०॥","dhāṃ dhīṃ dhūṃ dhūrjaṭeḥ patnī vāṃ vīṃ vūṃ vāgadhīśvarī | krāṃ krīṃ krūṃ kālikā devi śāṃ śīṃ śūṃ me śubhaṃ kuru || 10 ||")
        StotraVerse("हुं हुं हुङ्काररूपिण्यै जं जं जं जम्भनादिनी । भ्रां भ्रीं भ्रूं भैरवी भद्रे भवान्यै ते नमो नमः ॥ ११॥","huṃ huṃ huṃkārarūpiṇyai jaṃ jaṃ jaṃ jambhanādinī | bhrāṃ bhrīṃ bhrūṃ bhairavī bhadre bhavānyai te namo namaḥ || 11 ||")
        StotraVerse("अं कं चं टं तं पं यं शं वीं दुं ऐं वीं हं क्षं । धिजाग्रम् धिजाग्रं त्रोटय त्रोटय दीप्तं कुरु कुरु स्वाहा ॥ १२॥","aṃ kaṃ caṃ ṭaṃ taṃ paṃ yaṃ śaṃ vīṃ duṃ aiṃ vīṃ haṃ kṣaṃ | dhijāgram dhijāgraṃ troṭaya troṭaya dīptaṃ kuru kuru svāhā || 12 ||")
        StotraVerse("पां पीं पूं पार्वती पूर्णा खां खीं खूं खेचरी तथा । म्लां म्लीं म्लूं मूलविस्तीर्णा कुञ्जिकास्तोत्र हेतवे । सां सीं सूं सप्तशती देव्या मंत्रसिद्धिं कुरुष्व मे ॥ १३॥","pāṃ pīṃ pūṃ pārvatī pūrṇā khāṃ khīṃ khūṃ khecarī tathā | mlāṃ mlīṃ mlūṃ mūlavistīrṇā kuñjikāstotra hetave | sāṃ sīṃ sūṃ saptaśatī devyā mantrasiddhiṃ kuruṣva me || 13 ||")
        StotraVerse("कुञ्जिकायै नमो नमः । इदं तु कुञ्जिकास्तोत्रं मन्त्रजागर्तिहेतवे । अभक्ते नैव दातव्यं गोपितं रक्ष पार्वति ॥ १४॥","kuñjikāyai namo namaḥ | idaṃ tu kuñjikāstotraṃ mantrajAgartihetave | abhakte naiva dātavyaṃ gopitaṃ rakṣa pārvati || 14 ||")
        StotraVerse("यस्तु कुञ्जिकया देवि हीनां सप्तशतीं पठेत् । न तस्य जायते सिद्धिररण्ये रोदनं यथा ॥ १५॥","yastu kuñjikayā devi hīnāṃ saptaśatīṃ paṭhet | na tasya jāyate siddhiraraṇye rodanaṃ yathā || 15 ||")
        StotraVerse("इति श्रीरुद्रयामले गौरीतन्त्रे शिवपार्वतीसंवादे कुञ्जिकास्तोत्रं सम्पूर्णम् ।","iti śrīrudrayāmale gaurītantre śivapārvatīsaṃvāde kuñjikāstotraṃ sampūrṇam |")
        Text("Note : des variantes existent selon les recensions. Cette version suit la recension Rudrayāmala–Gaurītantra.",color=Muted,fontSize=11.sp,modifier=Modifier.padding(vertical=12.dp))
       }else{
        val verses=stotraLines(if (selectedStotra == 3) 2 else 1)
        Text(if(language=="fr")"Texte sanskrit · devanāgarī et IAST" else "Sanskrit text · Devanāgarī and IAST",color=Muted,fontSize=12.sp,modifier=Modifier.padding(bottom=8.dp))
        verses.forEach{verse->StotraVerse(verse.first,verse.second)}
        Text("Source text: recension du cycle de la Durgā Saptashatī. IAST generated from Devanāgarī.",color=Muted,fontSize=10.sp,modifier=Modifier.padding(vertical=12.dp))
       }
      }
     }
    }
   }
   }
  }
 }
}
@Composable private fun TridentMark(modifier:Modifier=Modifier,size:androidx.compose.ui.unit.Dp=24.dp){
 Canvas(modifier.size(size)){
  val w=this.size.width
  val h=this.size.height
  val p=Path().apply{
   moveTo(w*.5f,h*.94f); lineTo(w*.5f,h*.42f)
   moveTo(w*.5f,h*.48f); cubicTo(w*.25f,h*.48f,w*.16f,h*.31f,w*.16f,h*.12f)
   moveTo(w*.5f,h*.48f); cubicTo(w*.75f,h*.48f,w*.84f,h*.31f,w*.84f,h*.12f)
   moveTo(w*.5f,h*.42f); lineTo(w*.5f,h*.09f)
  }
  drawPath(p,Gold,style=Stroke(width=2.6.dp.toPx(),cap=androidx.compose.ui.graphics.StrokeCap.Round,join=androidx.compose.ui.graphics.StrokeJoin.Round))
  drawLine(Gold,Offset(w*.36f,h*.95f),Offset(w*.64f,h*.95f),strokeWidth=2.dp.toPx())
 }
}
@Composable private fun StotraVerse(devanagari:String,iast:String){
 Column(Modifier.fillMaxWidth().padding(vertical=9.dp)){
  Text(devanagari,color=Ink,fontSize=20.sp,lineHeight=31.sp)
  Text(iast,color=GoldSoft,fontSize=13.sp,lineHeight=21.sp,modifier=Modifier.padding(top=3.dp))
  Divider(color=GoldSoft.copy(alpha=.28f),modifier=Modifier.padding(top=9.dp))
 }
}
@Composable private fun Heading(title:String,subtitle:String){Text(title,fontSize=24.sp,fontWeight=FontWeight.Bold,color=Ink);Text(subtitle,fontSize=13.sp,color=Muted,modifier=Modifier.padding(top=4.dp,bottom=15.dp))}
@Composable private fun InfoCard(title:String,body:String){Card(Modifier.fillMaxWidth().padding(vertical=7.dp).border(1.dp,GoldSoft,RoundedCornerShape(14.dp)),shape=RoundedCornerShape(14.dp),colors=CardDefaults.cardColors(containerColor=Panel)){Column(Modifier.padding(15.dp)){Text(title,color=Gold,fontSize=11.sp,fontWeight=FontWeight.Bold);Text(body,color=Ink,fontSize=14.sp,modifier=Modifier.padding(top=4.dp))}}}
