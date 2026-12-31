"""Türkçe altyazılar için yüksek kesinlikli yazım denetimi.

İki katman kullanır:
1. Sık karıştırılan kelimeler sözlüğü (kesin düzeltmeler).
2. Türkçe sık kelimeler ve çekim ekleri sözlüğü üzerinden düzenleme mesafesi 1
   olan adaylar. Yanlış pozitifi azaltmak için aday kelimenin transkriptte
   geçmemesi ve büyük harfle başlamaması (özel ad) koşulu aranır.

Transkript ve OCR karşılaştırması yapılamıyorsa denetim "tespit edilemedi"
olarak raporlanır; burada yalnızca ölçülebilen bulgular döndürülür.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

from ..schemas import SpellingHit

# Yüksek kesinlikli, sık yapılan yazım yanlışları.
MISSPELLINGS: dict[str, str] = {
    "yanlız": "yalnız",
    "yanliz": "yalnız",
    "yanlızca": "yalnızca",
    "yanlızlar": "yalnızlar",
    "yalnış": "yanlış",
    "yalnışlık": "yanlışlık",
    "herkez": "herkes",
    "herkeze": "herkese",
    "herkezi": "herkesi",
    "herkezin": "herkesin",
    "herkezle": "herkesle",
    "birşey": "bir şey",
    "bişey": "bir şey",
    "birşeyi": "bir şeyi",
    "birşeye": "bir şeye",
    "birşeyin": "bir şeyin",
    "birşeyler": "bir şeyler",
    "birşeylerden": "bir şeylerden",
    "herşey": "her şey",
    "herşeyi": "her şeyi",
    "herşeye": "her şeye",
    "herşeyin": "her şeyin",
    "herşeyden": "her şeyden",
    "hiçbirşey": "hiçbir şey",
    "hiçbirşeyi": "hiçbir şeyi",
    "hiçkimse": "hiç kimse",
    "şuan": "şu an",
    "şuanda": "şu anda",
    "biranda": "bir anda",
    "herzaman": "her zaman",
    "hernekadar": "her ne kadar",
    "enazından": "en azından",
    "enaz": "en az",
    "malesef": "maalesef",
    "yada": "ya da",
    "farkettim": "fark ettim",
    "farkettin": "fark ettin",
    "farketmek": "fark etmek",
    "farketmez": "fark etmez",
    "farkediyor": "fark ediyor",
    "farkedersin": "fark edersin",
    "farkedilir": "fark edilir",
    "farketmeden": "fark etmeden",
    "farketmedim": "fark etmedim",
    "olucak": "olacak",
    "gelicek": "gelecek",
    "gidicek": "gidecek",
    "edicek": "edecek",
    "yapıcak": "yapacak",
    "yapıcaz": "yapacağız",
    "görücez": "göreceğiz",
    "görüceksin": "göreceksin",
    "dicem": "diyeceğim",
    "tabikide": "tabii ki de",
    "tabiki": "tabii ki",
    "orjinal": "orijinal",
    "orjinali": "orijinali",
    "klavuz": "kılavuz",
    "entellektüel": "entelektüel",
}

# Sık kullanılan Türkçe kelimeler ve kökler. Çekim ekleri ayrıca soyulur.
_COMMON_WORDS = """
acı acık acil aç açık açmak ad adım adil adres ağaç ağız ağır akıl akşam al alan alanında
alay alma almak alt altı altın ana anahtar ancak anlam anlamak anlat anlatmak anne anneanne
anı anında ara araba araç aralık arka arkasında armut artık asıl asla astar aş aşağı aşk
at ateş atla atmak av avuç ay ayak ayakkabı ayar ayı ayır ayna ayrı ayrıca az azar azıcık
baba bacak bağ bağla bahar bahçe bak bakalım bakmak bal balık balkon balon bana banyo bar
bas basit baskı baş başka başla başlamak başlık bat batı batmak bazen bazı bebek bedava
beden bekle beklemek bel belki belirt belki ben bence benim benzer benzin beraber bereket
beri beş beyaz bıçak bırak bırakmak biber bile bilgi bilgisayar bilmek bin bina bir biraz
birbir birçok biri birkaç birinci birleşik bisiklet bit bitki bitmek biz bize bizim boğaz
boş boşluk boy boya boyun bozuk böbrek böcek böl bölge bölüm böyle bu bucak buçuk budur
buğday bul bulmak bulut burun buse bütün büyük büyümek büyüteç bırak
cadde cadı cam can canım cebim cehennem ceket cevap cezve cıvata cilt cimri cuma cümle
çaba çabuk çağ çağır çal çalış çalışmak çalmak çamaşır çamur çanta çare çarşı çatal çatı
çay çek çekmek çene çeşit çeşme çevir çevre çiçek çift çiftlik çikolata çiz çizmek çocuk
çoğu çok çorap çorba çöl çöp çünkü
dağ daha dahi daima dakika dal dalga dalgın dam damak damla damat dans dar darı davet
davran dede değer değil değirmen demek demir demli deneme deniz ders dert destek devam
devir dış dışarı dilek dilim dinle dinlemek dinlenmek diş divan diye diğer doğa doğal
doğru doğrudan doğum doğum günü doktor dolap dolayı dolu domates domuz don donanım donmak
dost dosya doyar doğru dur durak durmadan durmak durum duvar duy duymak düğme düğün dükkan
dünya düş düşman düşün düşünmek düz düzelt düzey
eğer eğitim eğlence ekmek el elbise eldiven elek eleman elma elmak emek emin en enerji
engel enişte er erik erkek erken erte eser eski esnaf eş eşarp eşek eşit eşya et etkili
etmek etraf etrafında ev evet evren evvel eylem eylül ezber eziyet
fabrika fakat falan fare fark farklı farkında fayda faydalı fazla fena fener fıçı fıkra
fındık fırın fırlat fırça fırtına fısıltı fiyat fizik fidan fide fil filan file film
fincan fişek fiyonk fon font fotoğraf fırın
gaga galeri gar garaj garden garson gaz gazete gazoz gece geç geçen geçmek geçenlerde
gelecek gelen gelin gelişmek gelmek genç genel geniş gerçek geri gerilim getir getirmek
gezi gezmek gibi gider giriş girişim git gitmek giy giymek giysi gizli göl gölge gömlek
gönder görmek görüş göster gösteri götür götürmek gövde göz gözlük gözyaşı gramer gri grup
gübre gümüş gün günaydın gündem güneş güzel güzellik
haber hafta hafif hafıza hak hakim hakka haksız hala halı halk ham hamal hamam hamsi
hamur hangi hanım hane harabe harç hareket harf harika hasar hasret hasta hastane haşhaş
hat hatır hatırla hatırlamak hava havlu havuç havuz hayal hayat haydi hayır hayırlı
hayvan haz hazır hazırla hazırlamak hece hedef hediye heh helva hemen hep hepsi her
herhalde herkes herkesin hesap heves hey heyecan heybe hızlı hırs hırsız hırka hikaye
his hisset hissetmek hiç hiçbir hindi hobi hoş hoşça hoşuna hudut hukuk hurda hurma
huzur huzurlu hücre hüküm hür hüzün
ılık ırmak ısı ısınmak ısırmak ışık ışıklandırma ıslak ıslık
iade ibrik icat iç içecek içer içeri içinde içmek idare idrar ifade iftar iğne ihmal
iki ikinci ikram il ilaç ilan ile ileri iletişim ilgi ilgili ilik ilim ilk ilke imam
imdat imkan imla imza in inan inanmak incir indeks indir indirim inek ingilizce inmemek
insan insanlar inşaat inşallah ip ipek iplik iptal isim iskele israf istanbul istek
istemek ister istifa istihdam istisna iş işçi işitmek işlem işletme işte it itfaiye itibar
itiraz itmek iz izin izlemek izmarit
jandarma jel jeton jilet jimnastik jüri
kaba kabak kabuk kaburga kaç kaçmak kadar kadeh kader kadın kadıköy kafa kafes kâğıt
kahraman kahvaltı kahve kaç kahveci kal kalabalık kaldır kaldırmak kalem kaliteli
kalın kalk kalkmak kalp kalp kırıklığı kamera kamu kan kanat kanepe kanka kanun kapak
kapalı kapı kaplan kaplumbağa kapmak kaptan kara karar kardeş kare karınca karış karıştır
karıştırmak karpuz kart karşı karşılaş karşılık kas kaset kasık kasım kaş kaşık kat katıl
katman katı kavanoz kavga kavrul kavrulmak kavun kay kaybet kaydet kaynak kaynaştır kayısı
kaymak kaymaz kaz kaza kazak kazan kazmak kebap keçe keçi kedi kek kekik kelime kemer
kemik kenar kendi kendine kent kepçe kere kereste kes kesin keskin kesme ketçap kez
kılavuz kılıç kırmızı kısa kıyı kıyma kızmak kibrit kilim kilit kilo kim kimse kirli
kiraz kiraz kiriş kitap klasik klik kocaman koca koç kod koku kol koltuk koltuk altı
komşu konu konuş konuşmak konum kopya koru koruma korku korkmak koy koyu koyun koymak
köfte kök köpek köprü kör köşe kötü köy kredi krem kule kum kumaş kupa kural kurdele
kurşun kurt kurtar kurşun kalem kuru kuruluş kuş kuşak kutu kuyruk kuzu küçük küf küpe
kürk küs kütük kütüphane
la laf lahana lale lamba lastik lavabo lezzet leke lehçe lira lise limon lodos lokma
lokanta lüks lütfen
maaş macera mağara mahalle mahkeme makarna makas makine makyaj mal malzeme mama manav
manda mandal manzara market marul masa masal maske mat matbaa mavi mektup melek memur
merak merdiven merhaba mermer mesaj mesafe meslek meşe meşgul metin metre mevsim meyve
meze mısır mıknatıs miğfer miktar milyon mimar minare minder misafir motor moral
mor menekşe mutfak mutlu muşamba mühendis mühür müdür mümkün mürekkep müzik müşteri
nabız nane nar nasıl nasip nazik ne neden nedenle nedenleri neler nere nerede nereye
neşe neyse niçin nihayet nikah nine nişan niye nohut numara nutuk
oba ocak oda odun ofis oğlan oğul ok okul okuma okumak okunuş ol olay olgu olmak olta
olur olur olmaz omuz on onay ondokuz onuncu opera oran orda ordu organ orman orta ortak
ortaokul ortanca oruç ot otel otobüs otur oturmak otuz ova oyun oynamak oyuncak oyuncu
öbür ödev ödül öfke öğle öğren öğrenci öğrenmek öğretmen öğüt öl ölçü ölçmek ölüm ömür
ön önce öncelik önemli önlük öpmek ördek örnek örtü öteki öyle öz özel özellikle özet
özür
padişah pahalı paket palto pamuk panda pantolon papağan para parça parfüm park parlak
parmak pas pasaport pasif pasta patch patates patika patlıcan pazar pazartesi peki
pembe pencere perde peri perşembe peynir pınar pırıl pide pilot pirinç pişir pişirmek
plaj plan plastik poğaça polis pompa portakal posta poyraz pöti program puan puf böreği
pusula püre
radyo raf rağmen rahat rahatça rakam raket rakip ramazan renk resim resmiyet reçel
rehber reklam reçete rica rüya ruh rulo rüzgar
saat saba sabah sabır sabun saç sade sağ sağlam sağlık sağol sahil sahne sakal sakız
saksi saksı salata salatalık salça salı salıncak salon sanat sanatçı saniye sarı
sarım sarmısak sat satın satmak satranç savaş savaşmak savunma say sayfa saygı sayı
saymak sebep sebze seç seçim seçmek sedef sefer sekiz sel selam seksen semer semiz
sen senden seni sepet sepya ser serçe serin sermek sev sevgi sevinç sevmek seyir seyret
sıcak sıcaklık sıçan sıfat sıfır sığ sığır sıhhat sık sıkı sıkıntı sınav sınıf sınır
sıra sırt sıvı sigara sihirli sil silah silgi silmek simit sinek sinema sinir sirke
sistem sivri siz sizde soba sofra soğan soğuk sohbet sokak sol solucan somun son
sonra sonuç sopa sorgu soru sorun sorunlu sosyal soy soyadı soymak söğüt sönmek söyle
söylemek sözcük söz sözleşme spor su sucuk sun sunmak surat susam susmak süet süpür
süpürge sür süre sürmek süt süzgeç
şahıs şair şaka şam şampuan şans şapka şarap şarkı şaşırmak şehir şeker şekil şelale
şemsiye şerbet şeref şerit şey şeytan şıra şiir şimdi şimşek şirket şişe şişman şoför
şube şurup
tabak taban tablo tahta tahtakurusu tak takı takım takmak taksi talih tam tamam tamamen
tamir tarak tarçın tarhan tarım tarih tarla tat tatil tatlı tatmak tav tava tavşan
tavuk taze tazı tebeşir tehlike tekerlek tekne tel telefon tembel temel temiz temmuz
ten tencer temizlik tenis tepe tepsi ter tercih terlik ters tertemiz terzi tesadüf
teşekkür tekil tıraş tırnak tırtıl tuz tuğla tuhaf tur turist turşu tut tutkal tutmak
tutum tuvalet tuz tüfek tükenmez tünel türkü türlü tüy tüyolar
ucuz uç uçak uçmak uğraş uğur ulus umut un unut unutmak urgan uslu usta uygun uyku uyan
uyanmak uydur uydurmak uygun uyu uyumak uyuz uzak uzakta uzat uzun
üç üçgen üflemek ülke ültimatom ürün üst üstün üşenmek ütü ütülemek üzere üzüm üzüntü
vagon vakit vali valiz vapur var varlık vazo ve veda vekil ver vermek vezir vicdan vida
video vinç viraj virüs viski vişne voleybol vücut
yabancı yaka yakala yakalamak yakın yaklaş yakut yalan yalnız yalnızca yan yanak yanıt
yanlış yap yapboz yapmak yara yaralar yaramaz yarar yarış yarım yarın yasak yaslan yastık
yaş yaşam yaşamak yaşlı yat yatak yatmak yavaş yay yaya yayla yaz yazar yazı yazmak
yedi yeğen yemek yemek yemin yeni yeni yıl yer yerleşik yeşil yet yetenek yetiş yetki
yıka yıkamak yıl yıldız yılmak yine yirmi yiyim yoğurt yol yolla yolluk yorgan yormak
yorum yosun yön yönet yönetmek yörünge yük yüksek yürü yürümek yüz yüzbaşı yüzmek
zafer zaman zamir zarf zaten zebra zeytin zil zincir zor zorla zurna zürafa
""".split()

DICTIONARY: set[str] = set(_COMMON_WORDS)
# Sık kullanılan işlev sözcükleri ve günlük kelimeler (öneri motorunda yanlış
# pozitifleri önlemek için sözlüğe eklenir).
DICTIONARY.update(
    """
    için sizin bugün yarın dün akşam sabah öğle ikindi gece gibi ama fakat veya ancak
    ya da de mi mı mu mü ne nasıl neden niçin nerede nereye kim kime kimi kimin kimde
    kadar sonra önce şimdi yine tekrar hemen artık sadece yalnız birlikte her hiç hiçbir
    tüm bütün bazı birçok birkaç kendi başka diğer öyle böyle şöyle evet hayır tamam peki
    yani işte mesela örneğin ayrıca aynı şey şeyler şeyi şeye şeyin şeyden şeylerden
    tarif tarifi tarifler tarifini yemek yemekler yemekleri yemeklerin hazırla hazırlar
    hazırladım hazırladı hazırlıyor hazırlıyorum hazırlıyoruz kaydet kaydedin kaydetmeyi
    unut unutma unutmayın unutmayınca unutmayı unuturum dakika saniye saat gün hafta ay yıl
    lütfen teşekkürler teşekkür ederim merhaba selam hoşça kal görüşürüz
    """.split()
)

_SUFFIXES = sorted(
    {
        "lar", "ler", "ları", "leri", "ların", "lerin", "lara", "lere", "larda", "lerde",
        "lardan", "lerden", "larımız", "lerimiz", "dır", "dir", "dur", "dür", "tır", "tir",
        "tur", "tür", "lık", "lik", "luk", "lük", "sız", "siz", "suz", "süz", "sın", "sin",
        "sun", "sün", "ım", "im", "um", "üm", "ın", "in", "un", "ün", "ı", "i", "u", "ü",
        "a", "e", "ya", "ye", "yı", "yi", "yu", "yü", "da", "de", "ta", "te", "dan", "den",
        "tan", "ten", "nda", "nde", "ndan", "nden", "la", "le", "yla", "yle", "ki", "dı",
        "di", "du", "dü", "tı", "ti", "tu", "tü", "mış", "miş", "muş", "müş", "ıyor", "iyor",
        "uyor", "üyor", "acak", "ecek", "acağı", "eceği", "malı", "meli", "dık", "dik",
        "duk", "dük", "tık", "tik", "tuk", "tük", "sa", "se", "sak", "sek", "ken", "ınca",
        "ince", "unca", "ünce", "lı", "li", "lu", "lü", "cı", "ci", "cu", "cü", "mak", "mek",
        "ma", "me", "ış", "iş", "uş", "üş", "ayım", "eyim", "alım", "elim", "ınız", "iniz",
        "unuz", "ünüz", "mız", "miz", "muz", "müz", "nız", "niz", "nuz", "nüz", "ını", "ini",
        "unu", "ünü", "nın", "nin", "nun", "nün", "na", "ne", "la", "le", "ları", "leri",
        "dım", "dim", "dum", "düm", "tım", "tim", "tum", "tüm", "yın", "yin", "yun", "yün",
        "mayın", "meyin", "muyun", "müyün", "lığı", "liği", "luğu", "lüğü",
    },
    key=len,
    reverse=True,
)

_WORD_RE = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşü]+")


def tokenize_words(text: str) -> list[str]:
    return _WORD_RE.findall(text or "")


def normalize_tr(token: str) -> str:
    # Türkçe büyük İ/I harflerini küçültmeden önce eşlemek gerekir; aksi halde
    # Python'un lower() çağrısı İ için birleşik nokta üretir.
    return token.replace("İ", "i").replace("I", "ı").strip().lower()


def _is_known(word: str, depth: int = 0) -> bool:
    if word in DICTIONARY:
        return True
    if depth >= 2:
        return False
    # Çekim eki soyma: kök sözlükteyse kelime doğru kabul edilir. Ardışık
    # ekler (ör. kaydet-me-yi, unut-ma-yın) için en fazla iki katman soyulur.
    for suffix in _SUFFIXES:
        if len(word) > len(suffix) + 1 and word.endswith(suffix):
            stem = word[: -len(suffix)]
            if stem in DICTIONARY:
                return True
            # Ünlü düşmesi/ünsüz yumuşaması için kaba kök denemesi.
            if stem and stem[-1] in "ğı" and (stem[:-1] + ("k" if stem[-1] == "ğ" else "ı")) in DICTIONARY:
                return True
            if _is_known(stem, depth + 1):
                return True
    return False


def _edit_distance(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 1:
        return 2
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, start=1):
        current = [i]
        row_min = i
        for j, char_b in enumerate(b, start=1):
            cost = 0 if char_a == char_b else 1
            value = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            current.append(value)
            row_min = min(row_min, value)
        if row_min > 1:
            return 2
        previous = current
    return previous[-1]


def _suggest_by_distance(word: str) -> Optional[str]:
    if len(word) < 5:
        return None
    best: Optional[tuple[int, str]] = None
    for candidate in DICTIONARY:
        if abs(len(candidate) - len(word)) > 1:
            continue
        distance = _edit_distance(word, candidate)
        if distance == 1 and (best is None or (len(candidate), candidate) > (len(best[1]), best[1])):
            best = (distance, candidate)
    return best[1] if best else None


def check_text(text: str, transcript_words: Optional[Iterable[str]] = None) -> list[SpellingHit]:
    """Bir metin satırındaki yüksek kesinlikli yazım bulgularını döndürür."""
    known_in_transcript = {normalize_tr(word) for word in (transcript_words or [])}
    hits: list[SpellingHit] = []
    seen: set[str] = set()
    for raw in tokenize_words(text):
        lower = normalize_tr(raw)
        if lower in seen:
            continue
        seen.add(lower)
        if lower in MISSPELLINGS:
            hits.append(SpellingHit(wrong=raw, suggestion=MISSPELLINGS[lower]))
            continue
        # Tek harf, kısaltma, sayı içeren veya büyük harfle başlayan özel adları atla.
        if len(lower) < 4 or raw[:1].isupper():
            continue
        if _is_known(lower) or lower in known_in_transcript:
            continue
        suggestion = _suggest_by_distance(lower)
        if suggestion and suggestion != lower:
            hits.append(SpellingHit(wrong=raw, suggestion=suggestion))
    return hits
