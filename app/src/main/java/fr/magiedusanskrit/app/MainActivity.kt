package fr.magiedusanskrit.app

import android.os.Bundle
import android.content.Context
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
import androidx.compose.foundation.gestures.transformable
import androidx.compose.foundation.gestures.rememberTransformableState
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
import androidx.compose.ui.platform.LocalContext
import org.json.JSONArray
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
 var selectedText by remember{mutableIntStateOf(-1)}
 var selectedChapter by remember{mutableIntStateOf(0)}
 var selectedSubgroup by remember{mutableIntStateOf(0)}
 val appContext=LocalContext.current
 val gitaVerses=remember(appContext){loadGitaVerses(appContext)}
 val mandukyaEntries=remember(appContext){loadScriptureEntries(appContext,"mandukya_upanishad.json")}
 val kathaEntries=remember(appContext){loadScriptureEntries(appContext,"katha_upanishad.json")}
 val yogaEntries=remember(appContext){loadScriptureEntries(appContext,"yoga_sutras.json")}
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
 val tabs=if(language=="fr")listOf("Accueil","Textes","Jai Ma","Mantra","Darshan")else listOf("Home","Texts","Jai Ma","Mantra","Darshan")
 MaterialTheme(colorScheme=darkColorScheme(primary=Red,secondary=Gold,background=Ivory,surface=Panel,onSurface=Ink)){
  Scaffold(containerColor=Ivory,topBar={
   Box(Modifier.fillMaxWidth().height(220.dp).background(Dark).statusBarsPadding()){
    Image(painterResource(id=R.drawable.shakti_portrait),contentDescription="Śakti",contentScale=ContentScale.Crop,alignment=Alignment.TopCenter,modifier=Modifier.fillMaxHeight().width(150.dp).align(Alignment.CenterStart))
    Box(Modifier.fillMaxSize().background(Brush.horizontalGradient(0f to Color.Transparent,0.28f to Dark.copy(alpha=.35f),0.48f to Dark,1f to Dark)))
    Column(Modifier.align(Alignment.CenterEnd).fillMaxWidth(.72f).padding(end=10.dp,bottom=12.dp),horizontalAlignment=Alignment.CenterHorizontally){
     Row(Modifier.fillMaxWidth(),horizontalArrangement=Arrangement.End){Text("🇫🇷",Modifier.clickable{language="fr"}.padding(5.dp),color=if(language=="fr")Gold else Muted);Text("🇬🇧",Modifier.clickable{language="en"}.padding(5.dp),color=if(language=="en")Gold else Muted)}
     Text("चिदाकाश",fontSize=27.sp,color=Gold,fontWeight=FontWeight.Bold)
     Text("CHIDAKASHA",color=Ink,fontWeight=FontWeight.Bold,letterSpacing=1.1.sp,fontSize=12.sp,textAlign=TextAlign.Center,modifier=Modifier.padding(top=3.dp))
     Text("योगश्चित्तवृत्तिनिरोधः ॥१.२॥",color=Gold,fontSize=12.sp,fontWeight=FontWeight.Medium,textAlign=TextAlign.Center,maxLines=1,modifier=Modifier.padding(top=5.dp))
     Text("—  ॐ  —",color=Gold,fontSize=15.sp,modifier=Modifier.padding(top=2.dp))
    }
    Box(Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(1.dp).background(Gold))
   }
  },bottomBar={NavigationBar(containerColor=Dark){tabs.forEachIndexed{index,label->NavigationBarItem(selected=tab==index,onClick={tab=index;pagerScope.launch{pagerState.animateScrollToPage(index)}},icon={TraditionalNavMark(index)},label={Text(label,fontSize=10.sp)},colors=NavigationBarItemDefaults.colors(selectedIconColor=Gold,selectedTextColor=Gold,unselectedIconColor=Color.LightGray,unselectedTextColor=Color.LightGray,indicatorColor=Color(0xFF75141A)))}}}){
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

     }
     1->{
      val textTitles=listOf("Bhagavad Gītā","Māṇḍūkya Upaniṣad","Kaṭha Upaniṣad","Yoga Sūtra de Patañjali")
      val textDetails=if(language=="fr") listOf("18 chapitres · 701 entrées, variante 13.1 incluse","12 mantras","2 adhyāya · 6 vallī","4 pāda · 196 sūtra, recension suivie") else listOf("18 chapters · 701 entries, including variant 13.1","12 mantras","2 adhyāyas · 6 vallīs","4 pādas · 196 sūtras, selected recension")
      if(selectedText<0){
       Heading(if(language=="fr")"Textes sacrés" else "Sacred texts",if(language=="fr")"Textes sanskrits, translittération IAST et traduction." else "Sanskrit texts, IAST transliteration and translation.")
       textTitles.forEachIndexed{index,name->
        Card(Modifier.fillMaxWidth().padding(vertical=5.dp).clickable{selectedText=index;selectedChapter=0;selectedSubgroup=0},shape=RoundedCornerShape(14.dp),colors=CardDefaults.cardColors(containerColor=Panel)){
         Row(Modifier.fillMaxWidth().padding(15.dp),verticalAlignment=Alignment.CenterVertically){
          Text(when(index){0->"ॐ";1->"म";2->"क";else->"योग"},color=Gold,fontSize=24.sp,fontWeight=FontWeight.Medium,modifier=Modifier.padding(end=14.dp))
          Column(Modifier.weight(1f)){Text(name,color=Ink,fontSize=16.sp,fontWeight=FontWeight.SemiBold);Text(textDetails[index],color=Muted,fontSize=12.sp)}
          Icon(Icons.Default.ChevronRight,null,tint=Gold)
         }
        }
       }
       Text(if(language=="fr")"Les textes sont présentés selon leurs éditions de référence. Les variantes de recension sont signalées." else "Texts follow their reference editions. Recensional variants are identified.",color=Muted,fontSize=11.sp,modifier=Modifier.padding(top=14.dp))
      }else{
       Row(verticalAlignment=Alignment.CenterVertically){
        IconButton(onClick={selectedText=-1;selectedChapter=0}){Icon(Icons.Default.ArrowBack,null,tint=Gold)}
        Text(textTitles[selectedText],color=Gold,fontSize=19.sp,fontWeight=FontWeight.Bold)
       }
       when(selectedText){
        0->{
         val chapterNames=listOf(
          "अर्जुनविषादयोग","साङ्ख्ययोग","कर्मयोग","ज्ञानकर्मसंन्यासयोग","कर्मसंन्यासयोग","आत्मसंयमयोग",
          "ज्ञानविज्ञानयोग","अक्षरब्रह्मयोग","राजविद्याराजगुह्ययोग","विभूतियोग","विश्वरूपदर्शनयोग","भक्तियोग",
          "क्षेत्रक्षेत्रज्ञविभागयोग","गुणत्रयविभागयोग","पुरुषोत्तमयोग","दैवासुरसम्पद्विभागयोग","श्रद्धात्रयविभागयोग","मोक्षसंन्यासयोग"
         )
         if(selectedChapter==0){
          Heading(if(language=="fr")"Choisir un chapitre" else "Choose a chapter",if(language=="fr")"La Bhagavad Gītā · 18 chapitres" else "The Bhagavad Gītā · 18 chapters")
          chapterNames.forEachIndexed{index,name->
           val count=gitaVerses.count{it.chapter==index+1}
           Card(Modifier.fillMaxWidth().padding(vertical=4.dp).clickable{selectedChapter=index+1},shape=RoundedCornerShape(12.dp),colors=CardDefaults.cardColors(containerColor=Panel)){
            Row(Modifier.fillMaxWidth().padding(13.dp),verticalAlignment=Alignment.CenterVertically){
             Text(String.format(Locale.ROOT,"%02d",index+1),color=Gold,fontSize=18.sp,fontWeight=FontWeight.Bold,modifier=Modifier.padding(end=13.dp))
             Column(Modifier.weight(1f)){Text(name,color=Ink,fontSize=15.sp,fontWeight=FontWeight.SemiBold);Text(if(language=="fr")"$count versets" else "$count verses",color=Muted,fontSize=11.sp)}
             Icon(Icons.Default.ChevronRight,null,tint=Gold)
            }
           }
          }
          Text(if(language=="fr")"Édition de données : 701 entrées, avec la variante 13.1 conservée séparément selon la source. Certaines éditions présentent 700 versets." else "Data edition: 701 entries, retaining source variant 13.1 separately. Some editions present 700 verses.",color=Muted,fontSize=10.sp,modifier=Modifier.padding(vertical=12.dp))
         }else{
          Row(verticalAlignment=Alignment.CenterVertically){
           IconButton(onClick={selectedChapter=0}){Icon(Icons.Default.ArrowBack,null,tint=Gold)}
           Column(Modifier.weight(1f)){Text(if(language=="fr")"Chapitre $selectedChapter" else "Chapter $selectedChapter",color=Gold,fontSize=18.sp,fontWeight=FontWeight.Bold);Text(chapterNames[selectedChapter-1],color=Muted,fontSize=12.sp)}
          }
          val chapterVerses=gitaVerses.filter{it.chapter==selectedChapter}
          chapterVerses.forEach{verse->
           Column(Modifier.fillMaxWidth().padding(vertical=10.dp)){
            Text(verse.chapter.toString()+"."+verse.verse,color=Gold,fontSize=12.sp,fontWeight=FontWeight.Bold)
            Text(verse.devanagari,color=Ink,fontSize=20.sp,lineHeight=32.sp,modifier=Modifier.padding(top=5.dp))
            Text(verse.iast,color=Gold,fontSize=15.sp,lineHeight=24.sp,modifier=Modifier.padding(top=6.dp))
            val translation=if(language=="fr")verse.french else verse.english
            Text(translation.ifBlank{if(language=="fr")"Traduction française à intégrer pour ce passage." else "English translation not available for this passage."},color=Ink,fontSize=14.sp,lineHeight=22.sp,modifier=Modifier.padding(top=8.dp))
            Divider(color=GoldSoft.copy(alpha=.28f),modifier=Modifier.padding(top=10.dp))
           }
          }
          Text(if(language=="fr")"Traduction anglaise attribuée à Śrī Purohit Swami. Français : É.-L. Burnouf (1861), avec quatre passages traduits par Chidakasha lorsque la numérotation de cette édition diffère." else "English translation attributed to Śrī Purohit Swami. French: É.-L. Burnouf (1861), with four Chidakasha renderings where the edition numbering differs.",color=Muted,fontSize=10.sp,modifier=Modifier.padding(vertical=12.dp))
         }
        }
        1->{
         Heading("Māṇḍūkya Upaniṣad",if(language=="fr")"Atharvaveda · 12 mantras" else "Atharvaveda · 12 mantras")
         ScriptureEntryList(mandukyaEntries,language)
         Text(if(language=="fr")"Traductions française et anglaise originales Chidakasha, établies à partir des douze mantras sanskrits." else "Original Chidakasha French and English renderings based on the twelve Sanskrit mantras.",color=Muted,fontSize=10.sp,modifier=Modifier.padding(vertical=12.dp))
        }
        2->{
         Heading("Kaṭha Upaniṣad",if(language=="fr")"Kṛṣṇa Yajurveda · deux adhyāya, six vallī" else "Kṛṣṇa Yajurveda · two adhyāyas, six vallīs")
         if(selectedChapter==0){
          (1..2).forEach{chapter->
           Card(Modifier.fillMaxWidth().padding(vertical=4.dp).clickable{selectedChapter=chapter;selectedSubgroup=0},shape=RoundedCornerShape(12.dp),colors=CardDefaults.cardColors(containerColor=Panel)){
            Row(Modifier.fillMaxWidth().padding(13.dp),verticalAlignment=Alignment.CenterVertically){
             Text(if(chapter==1)"प्रथमाध्यायः" else "द्वितीयोध्यायः",color=Gold,fontSize=18.sp,modifier=Modifier.weight(1f))
             Text(if(language=="fr")"Adhyāya $chapter" else "Adhyāya $chapter",color=Muted,fontSize=12.sp)
             Icon(Icons.Default.ChevronRight,null,tint=Gold)
            }
           }
          }
         }else if(selectedSubgroup==0){
          Row(verticalAlignment=Alignment.CenterVertically){IconButton(onClick={selectedChapter=0}){Icon(Icons.Default.ArrowBack,null,tint=Gold)};Text(if(language=="fr")"Adhyāya $selectedChapter · choisir une vallī" else "Adhyāya $selectedChapter · choose a vallī",color=Gold,fontSize=16.sp,fontWeight=FontWeight.Bold)}
          (1..3).forEach{valli->
           val globalValli=(selectedChapter-1)*3+valli
           val count=kathaEntries.count{it.group==selectedChapter&&it.subgroup==valli}
           val mainMantraCount=kathaEntries.count{it.group==selectedChapter&&it.subgroup==valli&&it.kind!="peace_invocation"}
           Card(Modifier.fillMaxWidth().padding(vertical=4.dp).clickable{selectedSubgroup=valli},shape=RoundedCornerShape(12.dp),colors=CardDefaults.cardColors(containerColor=Panel)){
            Row(Modifier.fillMaxWidth().padding(13.dp),verticalAlignment=Alignment.CenterVertically){
             Column(Modifier.weight(1f)){Text(if(language=="fr")"Vallī $valli" else "Vallī $valli",color=Ink,fontSize=15.sp,fontWeight=FontWeight.SemiBold);Text(if(language=="fr"&&selectedChapter==2&&valli==3)"$mainMantraCount mantras + invocation de paix" else if(language=="fr")"$count mantras · référence $globalValli" else if(selectedChapter==2&&valli==3)"$mainMantraCount mantras + peace invocation" else "$count mantras · reference $globalValli",color=Muted,fontSize=11.sp)}
             Icon(Icons.Default.ChevronRight,null,tint=Gold)
            }
           }
          }
         }else{
          Row(verticalAlignment=Alignment.CenterVertically){IconButton(onClick={selectedSubgroup=0}){Icon(Icons.Default.ArrowBack,null,tint=Gold)};Text(if(language=="fr")"Adhyāya $selectedChapter · Vallī $selectedSubgroup" else "Adhyāya $selectedChapter · Vallī $selectedSubgroup",color=Gold,fontSize=15.sp,fontWeight=FontWeight.Bold)}
          ScriptureEntryList(kathaEntries.filter{it.group==selectedChapter&&it.subgroup==selectedSubgroup},language)
         }
         Text(if(language=="fr")"Le corpus compte 119 mantras principaux et une invocation de paix finale (2.3.19). Traduction anglaise : F. Max Müller (1884) ; traduction française originale Chidakasha." else "The corpus contains 119 principal mantras and a closing peace invocation (2.3.19). English: F. Max Müller (1884); French: original Chidakasha rendering.",color=Muted,fontSize=10.sp,modifier=Modifier.padding(vertical=12.dp))
        }
        else->{
         Heading("Yoga Sūtra de Patañjali",if(language=="fr")"Quatre pāda · 196 sūtra dans l’édition suivie" else "Four pādas · 196 sūtras in the selected edition")
         if(selectedChapter==0){
          val padaNames=listOf("Samādhi-pādaḥ","Sādhana-pādaḥ","Vibhūti-pādaḥ","Kaivalya-pādaḥ")
          padaNames.forEachIndexed{index,name->
           val count=yogaEntries.count{it.group==index+1}
           Card(Modifier.fillMaxWidth().padding(vertical=4.dp).clickable{selectedChapter=index+1},shape=RoundedCornerShape(12.dp),colors=CardDefaults.cardColors(containerColor=Panel)){
            Row(Modifier.fillMaxWidth().padding(13.dp),verticalAlignment=Alignment.CenterVertically){
             Text((index+1).toString(),color=Gold,fontSize=18.sp,fontWeight=FontWeight.Bold,modifier=Modifier.padding(end=12.dp))
             Column(Modifier.weight(1f)){Text(name,color=Ink,fontSize=15.sp,fontWeight=FontWeight.SemiBold);Text(if(language=="fr")"$count sūtra" else "$count sūtras",color=Muted,fontSize=11.sp)}
             Icon(Icons.Default.ChevronRight,null,tint=Gold)
            }
           }
          }
         }else{
          val padaNames=listOf("Samādhi-pādaḥ","Sādhana-pādaḥ","Vibhūti-pādaḥ","Kaivalya-pādaḥ")
          Row(verticalAlignment=Alignment.CenterVertically){IconButton(onClick={selectedChapter=0}){Icon(Icons.Default.ArrowBack,null,tint=Gold)};Text(padaNames[selectedChapter-1],color=Gold,fontSize=18.sp,fontWeight=FontWeight.Bold)}
          ScriptureEntryList(yogaEntries.filter{it.group==selectedChapter},language)
         }
         Text(if(language=="fr")"Texte et IAST issus de la source ITRANS ; traduction anglaise attribuée à Swami Vivekananda, Rāja Yoga (1896) ; traduction française originale Chidakasha, établie à partir des sūtra." else "IAST/Devanāgarī converted from the ITRANS source. English rendering attributed to Swami Vivekananda, Rāja Yoga (1896).",color=Muted,fontSize=10.sp,modifier=Modifier.padding(vertical=12.dp))
        }
       }
      }
     }
     3->{
      Heading(if(language=="fr")"Mantra" else "Mantra",if(language=="fr")"Espace dédié à la pratique des mantras." else "A dedicated space for mantra practice.")
      Spacer(Modifier.height(12.dp))
     }
     4->{
      var fullscreenImage by remember { mutableStateOf<Pair<Int,String>?>(null) }
      Heading("Darshan",if(language=="fr")"Galerie de figures spirituelles — touche une image pour l’agrandir." else "Gallery of spiritual figures — tap an image to enlarge.")
      // N'afficher que les fichiers photographiques réellement intégrés.
      // Les anciennes ressources XML décoratives ont été retirées de la galerie.
      DarshanGallerySection("Mahāvatār Bābājī", listOf(
       DarshanImage(R.drawable.babaji_user,"Mahāvatār Bābājī — portrait")
      )){fullscreenImage=it}
      DarshanGallerySection("Mā Durgā", listOf(
       DarshanImage(R.drawable.durga_user,"Mā Durgā — représentation")
      )){fullscreenImage=it}
      DarshanGallerySection("Mā Ānandamayī", listOf(
       DarshanImage(R.drawable.anandamayi_young,"Mā Ānandamayī — portrait de jeunesse")
      )){fullscreenImage=it}
      fullscreenImage?.let{(imageId,caption)->
       var zoom by remember(imageId) { mutableFloatStateOf(1f) }
       var pan by remember(imageId) { mutableStateOf(Offset.Zero) }
       val zoomState = rememberTransformableState { zoomChange, panChange, _ ->
        zoom = (zoom * zoomChange).coerceIn(1f, 4f)
        pan = if (zoom == 1f) Offset.Zero else pan + panChange
       }
       androidx.compose.ui.window.Dialog(onDismissRequest={fullscreenImage=null},properties=androidx.compose.ui.window.DialogProperties(usePlatformDefaultWidth=false)){
        Box(Modifier.fillMaxSize().background(Color.Black),contentAlignment=Alignment.Center){
         Image(painterResource(imageId),contentDescription=caption,contentScale=ContentScale.Fit,
          modifier=Modifier.fillMaxSize().padding(12.dp)
           .graphicsLayer(scaleX=zoom,scaleY=zoom,translationX=pan.x,translationY=pan.y)
           .transformable(state=zoomState))
         Text("×",color=Color.White,fontSize=34.sp,
          modifier=Modifier.align(Alignment.TopEnd).padding(18.dp).clickable{fullscreenImage=null})
        }
       }
      }
     }
     2->{
      if(selectedStotra<0){
        Heading("Jai Ma",if(language=="fr")"Textes traditionnels de la Durgā Saptashatī." else "Traditional texts from the Durgā Saptashatī.")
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


private data class ScriptureEntry(
 val group:Int,val subgroup:Int,val number:Int,val reference:String,
 val devanagari:String,val iast:String,val english:String,val french:String,val kind:String
)
private fun loadScriptureEntries(context:Context,assetName:String):List<ScriptureEntry>{
 return try{
  val raw=context.assets.open(assetName).bufferedReader(Charsets.UTF_8).use{it.readText()}
  val array=JSONArray(raw)
  (0 until array.length()).mapNotNull{index->
   val item=array.optJSONObject(index)?:return@mapNotNull null
   ScriptureEntry(item.optInt("group"),item.optInt("subgroup"),item.optInt("number"),item.optString("reference"),
    item.optString("devanagari").trim(),item.optString("iast").trim(),item.optString("english").trim(),item.optString("french").trim(),item.optString("kind",""))
  }.sortedWith(compareBy<ScriptureEntry>{it.group}.thenBy{it.subgroup}.thenBy{it.number})
 }catch(_:Exception){emptyList()}
}
@Composable private fun ScriptureEntryList(entries:List<ScriptureEntry>,language:String){
 entries.forEach{entry->
  Column(Modifier.fillMaxWidth().padding(vertical=10.dp)){
   Text(entry.reference+(if(entry.kind=="peace_invocation")" · "+(if(language=="fr")"Śānti-pāṭha" else "peace invocation") else ""),color=Gold,fontSize=12.sp,fontWeight=FontWeight.Bold)
   Text(entry.devanagari,color=Ink,fontSize=20.sp,lineHeight=32.sp,modifier=Modifier.padding(top=5.dp))
   Text(entry.iast,color=Gold,fontSize=15.sp,lineHeight=24.sp,modifier=Modifier.padding(top=6.dp))
   val translation=if(language=="fr")entry.french else entry.english
   Text(translation.ifBlank{if(language=="fr")"Traduction française à intégrer pour ce passage." else "English translation not available for this passage."},color=Ink,fontSize=14.sp,lineHeight=22.sp,modifier=Modifier.padding(top=8.dp))
   Divider(color=GoldSoft.copy(alpha=.28f),modifier=Modifier.padding(top=10.dp))
  }
 }
}

private data class GitaVerse(
 val chapter:Int,
 val verse:Int,
 val reference:String,
 val devanagari:String,
 val iast:String,
 val english:String,
 val french:String
)
private fun loadGitaVerses(context:Context):List<GitaVerse>{
 return try{
  val raw=context.assets.open("bhagavad_gita.json").bufferedReader(Charsets.UTF_8).use{it.readText()}
  val array=JSONArray(raw)
  (0 until array.length()).mapNotNull{index->
   val item=array.optJSONObject(index)?:return@mapNotNull null
   GitaVerse(
    chapter=item.optInt("chapter"),
    verse=item.optInt("verse"),
    reference=item.optString("reference"),
    devanagari=item.optString("devanagari").trim(),
    iast=item.optString("iast").trim(),
    english=item.optString("english").trim(),
    french=item.optString("french").trim()
   )
  }.sortedWith(compareBy<GitaVerse>{it.chapter}.thenBy{it.verse})
 }catch(_:Exception){emptyList()}
}
@Composable private fun TraditionalNavMark(index:Int){
 Box(Modifier.size(28.dp),contentAlignment=Alignment.Center){
  if(index==1){
   Text("ॐ",color=Gold,fontSize=27.sp,fontWeight=FontWeight.Normal,
    lineHeight=28.sp,textAlign=TextAlign.Center,modifier=Modifier.fillMaxWidth())
  }else{
   Canvas(Modifier.size(27.dp)){
    val w=size.width
    val h=size.height
    val g=Gold
    val stroke=Stroke(width=1.15.dp.toPx(),cap=androidx.compose.ui.graphics.StrokeCap.Round,join=androidx.compose.ui.graphics.StrokeJoin.Round)
    when(index){
     0->{ // lotus shrine: symmetrical petals and central flame
      val lotus=Path().apply{
       moveTo(w*.5f,h*.77f)
       cubicTo(w*.38f,h*.66f,w*.13f,h*.59f,w*.13f,h*.39f)
       cubicTo(w*.32f,h*.36f,w*.44f,h*.55f,w*.5f,h*.69f)
       cubicTo(w*.56f,h*.55f,w*.68f,h*.36f,w*.87f,h*.39f)
       cubicTo(w*.87f,h*.59f,w*.62f,h*.66f,w*.5f,h*.77f)
       moveTo(w*.5f,h*.66f)
       cubicTo(w*.35f,h*.49f,w*.38f,h*.29f,w*.5f,h*.16f)
       cubicTo(w*.62f,h*.29f,w*.65f,h*.49f,w*.5f,h*.66f)
      }
      drawPath(lotus,g,style=stroke)
      drawLine(g,Offset(w*.2f,h*.86f),Offset(w*.8f,h*.86f),1.15.dp.toPx())
      drawLine(g,Offset(w*.31f,h*.93f),Offset(w*.69f,h*.93f),.8.dp.toPx())
     }
     2->{ // trishula with central bindu and damaru hint
      val p=Path().apply{
       moveTo(w*.5f,h*.92f);lineTo(w*.5f,h*.34f)
       moveTo(w*.5f,h*.48f);cubicTo(w*.29f,h*.48f,w*.17f,h*.34f,w*.17f,h*.12f)
       moveTo(w*.5f,h*.48f);cubicTo(w*.71f,h*.48f,w*.83f,h*.34f,w*.83f,h*.12f)
       moveTo(w*.5f,h*.34f);lineTo(w*.5f,h*.08f)
      }
      drawPath(p,g,style=stroke)
      drawCircle(g,radius=1.35.dp.toPx(),center=Offset(w*.5f,h*.57f))
      drawLine(g,Offset(w*.37f,h*.94f),Offset(w*.63f,h*.94f),1.05.dp.toPx())
     }
     3->{ // japa mala, individual beads and tassel
      drawCircle(g,radius=w*.34f,center=Offset(w*.5f,h*.43f),style=stroke)
      for(i in 0 until 18){
       val a=(i*20f-90f)*Math.PI/180.0
       val x=w*.5f+w*.34f*kotlin.math.cos(a).toFloat()
       val y=h*.43f+w*.34f*kotlin.math.sin(a).toFloat()
       drawCircle(g,radius=.75.dp.toPx(),center=Offset(x,y))
      }
      drawLine(g,Offset(w*.5f,h*.77f),Offset(w*.5f,h*.88f),1.05.dp.toPx())
      drawCircle(g,radius=1.25.dp.toPx(),center=Offset(w*.5f,h*.92f))
     }
     else->{ // darshan: ornate eye inside a lotus-shaped almond
      val eye=Path().apply{
       moveTo(w*.06f,h*.5f)
       cubicTo(w*.27f,h*.19f,w*.72f,h*.19f,w*.94f,h*.5f)
       cubicTo(w*.72f,h*.81f,w*.27f,h*.81f,w*.06f,h*.5f)
       moveTo(w*.17f,h*.5f)
       quadraticTo(w*.5f,h*.26f,w*.83f,h*.5f)
       quadraticTo(w*.5f,h*.74f,w*.17f,h*.5f)
      }
      drawPath(eye,g,style=stroke)
      drawCircle(g,radius=w*.14f,center=Offset(w*.5f,h*.5f),style=stroke)
      drawCircle(g,radius=w*.045f,center=Offset(w*.5f,h*.5f))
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
  Text(iast,color=Gold,fontSize=17.sp,lineHeight=27.sp,modifier=Modifier.padding(top=6.dp))
  Divider(color=GoldSoft.copy(alpha=.28f),modifier=Modifier.padding(top=9.dp))
 }
}
@Composable private fun Heading(title:String,subtitle:String){Text(title,fontSize=24.sp,fontWeight=FontWeight.Bold,color=Ink);Text(subtitle,fontSize=13.sp,color=Muted,modifier=Modifier.padding(top=4.dp,bottom=15.dp))}
@Composable private fun InfoCard(title:String,body:String){Card(Modifier.fillMaxWidth().padding(vertical=7.dp).border(1.dp,GoldSoft,RoundedCornerShape(14.dp)),shape=RoundedCornerShape(14.dp),colors=CardDefaults.cardColors(containerColor=Panel)){Column(Modifier.padding(15.dp)){Text(title,color=Gold,fontSize=11.sp,fontWeight=FontWeight.Bold);Text(body,color=Ink,fontSize=14.sp,modifier=Modifier.padding(top=4.dp))}}}


private data class DarshanImage(val id:Int,val caption:String)
@Composable private fun DarshanGallerySection(title:String,images:List<DarshanImage>,onSelect:(Pair<Int,String>)->Unit){
 Text(title,color=Gold,fontSize=19.sp,fontWeight=FontWeight.Bold,modifier=Modifier.padding(top=16.dp,bottom=8.dp))
 LazyVerticalGrid(columns=GridCells.Fixed(2),modifier=Modifier.fillMaxWidth().height(((images.size+1)/2*190).dp),horizontalArrangement=Arrangement.spacedBy(8.dp),verticalArrangement=Arrangement.spacedBy(8.dp),userScrollEnabled=false){
  items(images){entry->
   Card(Modifier.fillMaxWidth().height(182.dp).clickable{onSelect(entry.id to entry.caption)},shape=RoundedCornerShape(12.dp),colors=CardDefaults.cardColors(containerColor=Panel)){
    Column{
     Image(painterResource(entry.id),contentDescription=entry.caption,contentScale=ContentScale.Fit,modifier=Modifier.fillMaxWidth().weight(1f).background(Color(0xFF101114)))
     Text(entry.caption,color=Ink,fontSize=11.sp,maxLines=2,modifier=Modifier.padding(7.dp))
    }
   }
  }
 }
}

private fun stotraLines(which: Int): List<Pair<String, String>> = when (which) {
    2 -> listOf(
        "ॐ नमश्चण्डिकायै ।" to "oṃ namaścaṇḍikāyai |",
        "मार्कण्डेय उवाच ।" to "mārkaṇḍeya uvāca |"
    )
    else -> listOf(
        "ॐ नमश्चण्डिकायै ।" to "oṃ namaścaṇḍikāyai |",
        "जयन्ती मङ्गला काली भद्रकाली कपालिनी । दुर्गा क्षमा शिवा धात्री स्वाहा स्वधा नमोऽस्तुते ॥" to "jayantī maṅgalā kālī bhadrakālī kapālinī | durgā kṣamā śivā dhātrī svāhā svadhā namo'stute ||"
    )
}
