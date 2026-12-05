# Generado por build-catalog.mjs desde catalog.json y las tablas Unicode de Node: no editar a mano.
# Lo cargan catalog.sh y verify.sh. Bash 3.2 o más nuevo: sin arrays asociativos, todo en funciones case y arrays.
# shellcheck disable=SC2034

EMOJI_CATEGORY_NAMES=('environment' 'os' 'fileType')
# Pares categoría y emoji, en el orden de catalog.json: verify.sh revisa cada emoji del catálogo.
EMOJI_CATALOG_ENTRIES=(
  'environment' '🧪' 'environment' '🚨' 'environment' '💻' 'os' '🍎' 'os' '🐧' 'os' '🪟' 'os' '📱' 'fileType' '📄' 'fileType' '🎨' 'fileType' '🎬' 'fileType' '🎵' 'fileType' '📦' 'fileType' '📊'
)

# "categoría:alias normalizado" -> emoji.
_emoji_alias() {
  case $1 in
    'environment:test'|'environment:tests'|'environment:testing'|'environment:qa'|'environment:staging'|'environment:stage'|'environment:sandbox'|'environment:release'|'environment:rc'|'environment:preprod'|'environment:pre-prod'|'environment:uat'|'environment:pruebas'|'environment:prueba') REPLY='🧪' ;;
    'environment:prod'|'environment:production'|'environment:produccion'|'environment:live') REPLY='🚨' ;;
    'environment:dev'|'environment:development'|'environment:desarrollo'|'environment:local') REPLY='💻' ;;
    'os:macos'|'os:mac'|'os:osx'|'os:darwin') REPLY='🍎' ;;
    'os:linux'|'os:ubuntu'|'os:debian'|'os:fedora'|'os:arch') REPLY='🐧' ;;
    'os:windows'|'os:win32'|'os:win') REPLY='🪟' ;;
    'os:android'|'os:ios'|'os:ipados'|'os:mobile'|'os:movil') REPLY='📱' ;;
    'fileType:document'|'fileType:documento'|'fileType:doc'|'fileType:docx'|'fileType:pdf'|'fileType:txt'|'fileType:md'|'fileType:markdown') REPLY='📄' ;;
    'fileType:image'|'fileType:imagen'|'fileType:png'|'fileType:jpg'|'fileType:jpeg'|'fileType:gif'|'fileType:webp'|'fileType:svg') REPLY='🎨' ;;
    'fileType:video'|'fileType:mp4'|'fileType:mov'|'fileType:webm') REPLY='🎬' ;;
    'fileType:audio'|'fileType:mp3'|'fileType:wav'|'fileType:ogg'|'fileType:flac') REPLY='🎵' ;;
    'fileType:archive'|'fileType:zip'|'fileType:tar'|'fileType:tgz'|'fileType:gz'|'fileType:package'|'fileType:paquete') REPLY='📦' ;;
    'fileType:spreadsheet'|'fileType:planilla'|'fileType:xlsx'|'fileType:csv') REPLY='📊' ;;
    *) return 1 ;;
  esac
}

# Nombre de país normalizado (español, inglés o de uso común) -> código ISO.
_emoji_country_code_for_name() {
  case $1 in
    'isla de la ascension'|'ascension island') REPLY='AC' ;;
    'andorra') REPLY='AD' ;;
    'emiratos arabes unidos'|'united arab emirates') REPLY='AE' ;;
    'afganistan'|'afghanistan') REPLY='AF' ;;
    'antigua y barbuda'|'antigua & barbuda') REPLY='AG' ;;
    'anguila'|'anguilla') REPLY='AI' ;;
    'albania') REPLY='AL' ;;
    'armenia') REPLY='AM' ;;
    'angola') REPLY='AO' ;;
    'antartida'|'antarctica') REPLY='AQ' ;;
    'argentina') REPLY='AR' ;;
    'samoa americana'|'american samoa') REPLY='AS' ;;
    'austria') REPLY='AT' ;;
    'australia') REPLY='AU' ;;
    'aruba') REPLY='AW' ;;
    'islas aland'|'aland islands') REPLY='AX' ;;
    'azerbaiyan'|'azerbaijan') REPLY='AZ' ;;
    'bosnia y herzegovina'|'bosnia & herzegovina') REPLY='BA' ;;
    'barbados') REPLY='BB' ;;
    'banglades'|'bangladesh') REPLY='BD' ;;
    'belgica'|'belgium') REPLY='BE' ;;
    'burkina faso') REPLY='BF' ;;
    'bulgaria') REPLY='BG' ;;
    'barein'|'bahrain') REPLY='BH' ;;
    'burundi') REPLY='BI' ;;
    'benin') REPLY='BJ' ;;
    'san bartolome'|'st. barthelemy') REPLY='BL' ;;
    'bermudas'|'bermuda') REPLY='BM' ;;
    'brunei') REPLY='BN' ;;
    'bolivia') REPLY='BO' ;;
    'caribe neerlandes'|'caribbean netherlands') REPLY='BQ' ;;
    'brasil'|'brazil') REPLY='BR' ;;
    'bahamas') REPLY='BS' ;;
    'butan'|'bhutan') REPLY='BT' ;;
    'isla bouvet'|'bouvet island') REPLY='BV' ;;
    'botsuana'|'botswana') REPLY='BW' ;;
    'bielorrusia'|'belarus') REPLY='BY' ;;
    'belice'|'belize') REPLY='BZ' ;;
    'canada') REPLY='CA' ;;
    'islas cocos'|'cocos (keeling) islands') REPLY='CC' ;;
    'republica democratica del congo'|'congo - kinshasa') REPLY='CD' ;;
    'republica centroafricana'|'central african republic') REPLY='CF' ;;
    'congo'|'congo - brazzaville') REPLY='CG' ;;
    'suiza'|'switzerland') REPLY='CH' ;;
    'cote d’ivoire') REPLY='CI' ;;
    'islas cook'|'cook islands') REPLY='CK' ;;
    'chile') REPLY='CL' ;;
    'camerun'|'cameroon') REPLY='CM' ;;
    'china') REPLY='CN' ;;
    'colombia') REPLY='CO' ;;
    'isla clipperton'|'clipperton island') REPLY='CP' ;;
    'costa rica') REPLY='CR' ;;
    'cuba') REPLY='CU' ;;
    'cabo verde'|'cape verde') REPLY='CV' ;;
    'curazao'|'curacao') REPLY='CW' ;;
    'isla de navidad'|'christmas island') REPLY='CX' ;;
    'chipre'|'cyprus') REPLY='CY' ;;
    'chequia'|'czechia') REPLY='CZ' ;;
    'alemania'|'germany') REPLY='DE' ;;
    'diego garcia') REPLY='DG' ;;
    'yibuti'|'djibouti') REPLY='DJ' ;;
    'dinamarca'|'denmark') REPLY='DK' ;;
    'dominica') REPLY='DM' ;;
    'republica dominicana'|'dominican republic') REPLY='DO' ;;
    'argelia'|'algeria') REPLY='DZ' ;;
    'ceuta y melilla'|'ceuta & melilla') REPLY='EA' ;;
    'ecuador') REPLY='EC' ;;
    'estonia') REPLY='EE' ;;
    'egipto'|'egypt') REPLY='EG' ;;
    'sahara occidental'|'western sahara') REPLY='EH' ;;
    'eritrea') REPLY='ER' ;;
    'espana'|'spain') REPLY='ES' ;;
    'etiopia'|'ethiopia') REPLY='ET' ;;
    'union europea'|'european union') REPLY='EU' ;;
    'finlandia'|'finland') REPLY='FI' ;;
    'fiyi'|'fiji') REPLY='FJ' ;;
    'islas malvinas'|'falkland islands') REPLY='FK' ;;
    'micronesia') REPLY='FM' ;;
    'islas feroe'|'faroe islands') REPLY='FO' ;;
    'francia'|'france') REPLY='FR' ;;
    'gabon') REPLY='GA' ;;
    'reino unido'|'united kingdom'|'uk'|'inglaterra') REPLY='GB' ;;
    'granada'|'grenada') REPLY='GD' ;;
    'georgia') REPLY='GE' ;;
    'guayana francesa'|'french guiana') REPLY='GF' ;;
    'guernesey'|'guernsey') REPLY='GG' ;;
    'ghana') REPLY='GH' ;;
    'gibraltar') REPLY='GI' ;;
    'groenlandia'|'greenland') REPLY='GL' ;;
    'gambia') REPLY='GM' ;;
    'guinea') REPLY='GN' ;;
    'guadalupe'|'guadeloupe') REPLY='GP' ;;
    'guinea ecuatorial'|'equatorial guinea') REPLY='GQ' ;;
    'grecia'|'greece') REPLY='GR' ;;
    'islas georgia del sur y sandwich del sur'|'south georgia & south sandwich islands') REPLY='GS' ;;
    'guatemala') REPLY='GT' ;;
    'guam') REPLY='GU' ;;
    'guinea-bisau'|'guinea-bissau') REPLY='GW' ;;
    'guyana') REPLY='GY' ;;
    'rae de hong kong (china)'|'hong kong sar china') REPLY='HK' ;;
    'islas heard y mcdonald'|'heard & mcdonald islands') REPLY='HM' ;;
    'honduras') REPLY='HN' ;;
    'croacia'|'croatia') REPLY='HR' ;;
    'haiti') REPLY='HT' ;;
    'hungria'|'hungary') REPLY='HU' ;;
    'canarias'|'canary islands') REPLY='IC' ;;
    'indonesia') REPLY='ID' ;;
    'irlanda'|'ireland') REPLY='IE' ;;
    'israel') REPLY='IL' ;;
    'isla de man'|'isle of man') REPLY='IM' ;;
    'india') REPLY='IN' ;;
    'territorio britanico del oceano indico'|'british indian ocean territory') REPLY='IO' ;;
    'irak'|'iraq') REPLY='IQ' ;;
    'iran') REPLY='IR' ;;
    'islandia'|'iceland') REPLY='IS' ;;
    'italia'|'italy') REPLY='IT' ;;
    'jersey') REPLY='JE' ;;
    'jamaica') REPLY='JM' ;;
    'jordania'|'jordan') REPLY='JO' ;;
    'japon'|'japan') REPLY='JP' ;;
    'kenia'|'kenya') REPLY='KE' ;;
    'kirguistan'|'kyrgyzstan') REPLY='KG' ;;
    'camboya'|'cambodia') REPLY='KH' ;;
    'kiribati') REPLY='KI' ;;
    'comoras'|'comoros') REPLY='KM' ;;
    'san cristobal y nieves'|'st. kitts & nevis') REPLY='KN' ;;
    'corea del norte'|'north korea') REPLY='KP' ;;
    'corea del sur'|'south korea') REPLY='KR' ;;
    'kuwait') REPLY='KW' ;;
    'islas caiman'|'cayman islands') REPLY='KY' ;;
    'kazajistan'|'kazakhstan') REPLY='KZ' ;;
    'laos') REPLY='LA' ;;
    'libano'|'lebanon') REPLY='LB' ;;
    'santa lucia'|'st. lucia') REPLY='LC' ;;
    'liechtenstein') REPLY='LI' ;;
    'sri lanka') REPLY='LK' ;;
    'liberia') REPLY='LR' ;;
    'lesoto'|'lesotho') REPLY='LS' ;;
    'lituania'|'lithuania') REPLY='LT' ;;
    'luxemburgo'|'luxembourg') REPLY='LU' ;;
    'letonia'|'latvia') REPLY='LV' ;;
    'libia'|'libya') REPLY='LY' ;;
    'marruecos'|'morocco') REPLY='MA' ;;
    'monaco') REPLY='MC' ;;
    'moldavia'|'moldova') REPLY='MD' ;;
    'montenegro') REPLY='ME' ;;
    'san martin'|'st. martin') REPLY='MF' ;;
    'madagascar') REPLY='MG' ;;
    'islas marshall'|'marshall islands') REPLY='MH' ;;
    'macedonia del norte'|'north macedonia') REPLY='MK' ;;
    'mali') REPLY='ML' ;;
    'myanmar (birmania)'|'myanmar (burma)') REPLY='MM' ;;
    'mongolia') REPLY='MN' ;;
    'rae de macao (china)'|'macao sar china') REPLY='MO' ;;
    'islas marianas del norte'|'northern mariana islands') REPLY='MP' ;;
    'martinica'|'martinique') REPLY='MQ' ;;
    'mauritania') REPLY='MR' ;;
    'montserrat') REPLY='MS' ;;
    'malta') REPLY='MT' ;;
    'mauricio'|'mauritius') REPLY='MU' ;;
    'maldivas'|'maldives') REPLY='MV' ;;
    'malaui'|'malawi') REPLY='MW' ;;
    'mexico') REPLY='MX' ;;
    'malasia'|'malaysia') REPLY='MY' ;;
    'mozambique') REPLY='MZ' ;;
    'namibia') REPLY='NA' ;;
    'nueva caledonia'|'new caledonia') REPLY='NC' ;;
    'niger') REPLY='NE' ;;
    'isla norfolk'|'norfolk island') REPLY='NF' ;;
    'nigeria') REPLY='NG' ;;
    'nicaragua') REPLY='NI' ;;
    'paises bajos'|'netherlands') REPLY='NL' ;;
    'noruega'|'norway') REPLY='NO' ;;
    'nepal') REPLY='NP' ;;
    'nauru') REPLY='NR' ;;
    'niue') REPLY='NU' ;;
    'nueva zelanda'|'new zealand') REPLY='NZ' ;;
    'oman') REPLY='OM' ;;
    'panama') REPLY='PA' ;;
    'peru') REPLY='PE' ;;
    'polinesia francesa'|'french polynesia') REPLY='PF' ;;
    'papua nueva guinea'|'papua new guinea') REPLY='PG' ;;
    'filipinas'|'philippines') REPLY='PH' ;;
    'pakistan') REPLY='PK' ;;
    'polonia'|'poland') REPLY='PL' ;;
    'san pedro y miquelon'|'st. pierre & miquelon') REPLY='PM' ;;
    'islas pitcairn'|'pitcairn islands') REPLY='PN' ;;
    'puerto rico') REPLY='PR' ;;
    'territorios palestinos'|'palestinian territories') REPLY='PS' ;;
    'portugal') REPLY='PT' ;;
    'palaos'|'palau') REPLY='PW' ;;
    'paraguay') REPLY='PY' ;;
    'catar'|'qatar') REPLY='QA' ;;
    'reunion') REPLY='RE' ;;
    'rumania'|'romania') REPLY='RO' ;;
    'serbia') REPLY='RS' ;;
    'rusia'|'russia') REPLY='RU' ;;
    'ruanda'|'rwanda') REPLY='RW' ;;
    'arabia saudi'|'saudi arabia') REPLY='SA' ;;
    'islas salomon'|'solomon islands') REPLY='SB' ;;
    'seychelles') REPLY='SC' ;;
    'sudan') REPLY='SD' ;;
    'suecia'|'sweden') REPLY='SE' ;;
    'singapur'|'singapore') REPLY='SG' ;;
    'santa elena'|'st. helena') REPLY='SH' ;;
    'eslovenia'|'slovenia') REPLY='SI' ;;
    'svalbard y jan mayen'|'svalbard & jan mayen') REPLY='SJ' ;;
    'eslovaquia'|'slovakia') REPLY='SK' ;;
    'sierra leona'|'sierra leone') REPLY='SL' ;;
    'san marino') REPLY='SM' ;;
    'senegal') REPLY='SN' ;;
    'somalia') REPLY='SO' ;;
    'surinam'|'suriname') REPLY='SR' ;;
    'sudan del sur'|'south sudan') REPLY='SS' ;;
    'santo tome y principe'|'sao tome & principe') REPLY='ST' ;;
    'el salvador') REPLY='SV' ;;
    'sint maarten') REPLY='SX' ;;
    'siria'|'syria') REPLY='SY' ;;
    'esuatini'|'eswatini') REPLY='SZ' ;;
    'tristan de acuna'|'tristan da cunha') REPLY='TA' ;;
    'islas turcas y caicos'|'turks & caicos islands') REPLY='TC' ;;
    'chad') REPLY='TD' ;;
    'territorios australes franceses'|'french southern territories') REPLY='TF' ;;
    'togo') REPLY='TG' ;;
    'tailandia'|'thailand') REPLY='TH' ;;
    'tayikistan'|'tajikistan') REPLY='TJ' ;;
    'tokelau') REPLY='TK' ;;
    'timor-leste') REPLY='TL' ;;
    'turkmenistan') REPLY='TM' ;;
    'tunez'|'tunisia') REPLY='TN' ;;
    'tonga') REPLY='TO' ;;
    'turquia'|'turkiye') REPLY='TR' ;;
    'trinidad y tobago'|'trinidad & tobago') REPLY='TT' ;;
    'tuvalu') REPLY='TV' ;;
    'taiwan') REPLY='TW' ;;
    'tanzania') REPLY='TZ' ;;
    'ucrania'|'ukraine') REPLY='UA' ;;
    'uganda') REPLY='UG' ;;
    'islas menores alejadas de ee. uu.'|'u.s. outlying islands') REPLY='UM' ;;
    'naciones unidas'|'united nations') REPLY='UN' ;;
    'estados unidos'|'united states'|'estados unidos de america'|'usa'|'eeuu') REPLY='US' ;;
    'uruguay') REPLY='UY' ;;
    'uzbekistan') REPLY='UZ' ;;
    'ciudad del vaticano'|'vatican city') REPLY='VA' ;;
    'san vicente y las granadinas'|'st. vincent & grenadines') REPLY='VC' ;;
    'venezuela') REPLY='VE' ;;
    'islas virgenes britanicas'|'british virgin islands') REPLY='VG' ;;
    'islas virgenes de ee. uu.'|'u.s. virgin islands') REPLY='VI' ;;
    'vietnam') REPLY='VN' ;;
    'vanuatu') REPLY='VU' ;;
    'wallis y futuna'|'wallis & futuna') REPLY='WF' ;;
    'samoa') REPLY='WS' ;;
    'kosovo') REPLY='XK' ;;
    'yemen') REPLY='YE' ;;
    'mayotte') REPLY='YT' ;;
    'sudafrica'|'south africa') REPLY='ZA' ;;
    'zambia') REPLY='ZM' ;;
    'zimbabue'|'zimbabwe') REPLY='ZW' ;;
    *) return 1 ;;
  esac
}

# Código de región viejo o alias -> código vigente con bandera.
_emoji_region_alias() {
  case $1 in
    'AN') REPLY='CW' ;;
    'BU') REPLY='MM' ;;
    'CS'|'YU') REPLY='RS' ;;
    'CT') REPLY='KI' ;;
    'DD') REPLY='DE' ;;
    'DY') REPLY='BJ' ;;
    'FQ'|'NQ') REPLY='AQ' ;;
    'FX') REPLY='FR' ;;
    'HV') REPLY='BF' ;;
    'JT'|'MI'|'PU'|'WK') REPLY='UM' ;;
    'NH') REPLY='VU' ;;
    'NT') REPLY='SA' ;;
    'PC') REPLY='FM' ;;
    'PZ') REPLY='PA' ;;
    'QU') REPLY='EU' ;;
    'RH') REPLY='ZW' ;;
    'SU') REPLY='RU' ;;
    'TP') REPLY='TL' ;;
    'UK') REPLY='GB' ;;
    'VD') REPLY='VN' ;;
    'YD') REPLY='YE' ;;
    'ZR') REPLY='CD' ;;
    *) return 1 ;;
  esac
}

# Sale con 0 si el código ISO tiene bandera RGI.
_emoji_is_country_code() {
  case $1 in
    AC|AD|AE|AF|AG|AI|AL|AM|AO|AQ|AR|AS|AT|AU|AW|AX|AZ|BA|BB|BD|BE|BF|BG|BH|BI|BJ|BL|BM|BN|BO|BQ|BR|BS|BT|BV|BW|BY|BZ|CA|CC|CD|CF|CG|CH|CI|CK|CL|CM|CN|CO|CP|CR|CU|CV|CW|CX|CY|CZ|DE|DG|DJ|DK|DM|DO|DZ|EA|EC|EE|EG|EH|ER|ES|ET|EU|FI|FJ|FK|FM|FO|FR|GA|GB|GD|GE|GF|GG|GH|GI|GL|GM|GN|GP|GQ|GR|GS|GT|GU|GW|GY|HK|HM|HN|HR|HT|HU|IC|ID|IE|IL|IM|IN|IO|IQ|IR|IS|IT|JE|JM|JO|JP|KE|KG|KH|KI|KM|KN|KP|KR|KW|KY|KZ|LA|LB|LC|LI|LK|LR|LS|LT|LU|LV|LY|MA|MC|MD|ME|MF|MG|MH|MK|ML|MM|MN|MO|MP|MQ|MR|MS|MT|MU|MV|MW|MX|MY|MZ|NA|NC|NE|NF|NG|NI|NL|NO|NP|NR|NU|NZ|OM|PA|PE|PF|PG|PH|PK|PL|PM|PN|PR|PS|PT|PW|PY|QA|RE|RO|RS|RU|RW|SA|SB|SC|SD|SE|SG|SH|SI|SJ|SK|SL|SM|SN|SO|SR|SS|ST|SV|SX|SY|SZ|TA|TC|TD|TF|TG|TH|TJ|TK|TL|TM|TN|TO|TR|TT|TV|TW|TZ|UA|UG|UM|UN|US|UY|UZ|VA|VC|VE|VG|VI|VN|VU|WF|WS|XK|YE|YT|ZA|ZM|ZW) return 0 ;;
  esac
  return 1
}

# Code point decimal -> NFD sin diacríticos y en minúsculas, cuando no sale de las otras tablas.
_emoji_fold_code_point() {
  case $1 in
    '192'|'193'|'194'|'195'|'196'|'197'|'224'|'225'|'226'|'227'|'228'|'229'|'256'|'257'|'258'|'259'|'260'|'261'|'461'|'462'|'478'|'479'|'480'|'481'|'506'|'507'|'512'|'513'|'514'|'515'|'550'|'551'|'7680'|'7681'|'7840'|'7841'|'7842'|'7843'|'7844'|'7845'|'7846'|'7847'|'7848'|'7849'|'7850'|'7851'|'7852'|'7853'|'7854'|'7855'|'7856'|'7857'|'7858'|'7859'|'7860'|'7861'|'7862'|'7863'|'8491') REPLY='a' ;;
    '199'|'231'|'262'|'263'|'264'|'265'|'266'|'267'|'268'|'269'|'7688'|'7689') REPLY='c' ;;
    '200'|'201'|'202'|'203'|'232'|'233'|'234'|'235'|'274'|'275'|'276'|'277'|'278'|'279'|'280'|'281'|'282'|'283'|'516'|'517'|'518'|'519'|'552'|'553'|'7700'|'7701'|'7702'|'7703'|'7704'|'7705'|'7706'|'7707'|'7708'|'7709'|'7864'|'7865'|'7866'|'7867'|'7868'|'7869'|'7870'|'7871'|'7872'|'7873'|'7874'|'7875'|'7876'|'7877'|'7878'|'7879') REPLY='e' ;;
    '204'|'205'|'206'|'207'|'236'|'237'|'238'|'239'|'296'|'297'|'298'|'299'|'300'|'301'|'302'|'303'|'304'|'463'|'464'|'520'|'521'|'522'|'523'|'7724'|'7725'|'7726'|'7727'|'7880'|'7881'|'7882'|'7883') REPLY='i' ;;
    '209'|'241'|'323'|'324'|'325'|'326'|'327'|'328'|'504'|'505'|'7748'|'7749'|'7750'|'7751'|'7752'|'7753'|'7754'|'7755') REPLY='n' ;;
    '210'|'211'|'212'|'213'|'214'|'242'|'243'|'244'|'245'|'246'|'332'|'333'|'334'|'335'|'336'|'337'|'416'|'417'|'465'|'466'|'490'|'491'|'492'|'493'|'524'|'525'|'526'|'527'|'554'|'555'|'556'|'557'|'558'|'559'|'560'|'561'|'7756'|'7757'|'7758'|'7759'|'7760'|'7761'|'7762'|'7763'|'7884'|'7885'|'7886'|'7887'|'7888'|'7889'|'7890'|'7891'|'7892'|'7893'|'7894'|'7895'|'7896'|'7897'|'7898'|'7899'|'7900'|'7901'|'7902'|'7903'|'7904'|'7905'|'7906'|'7907') REPLY='o' ;;
    '217'|'218'|'219'|'220'|'249'|'250'|'251'|'252'|'360'|'361'|'362'|'363'|'364'|'365'|'366'|'367'|'368'|'369'|'370'|'371'|'431'|'432'|'467'|'468'|'469'|'470'|'471'|'472'|'473'|'474'|'475'|'476'|'532'|'533'|'534'|'535'|'7794'|'7795'|'7796'|'7797'|'7798'|'7799'|'7800'|'7801'|'7802'|'7803'|'7908'|'7909'|'7910'|'7911'|'7912'|'7913'|'7914'|'7915'|'7916'|'7917'|'7918'|'7919'|'7920'|'7921') REPLY='u' ;;
    '221'|'253'|'255'|'374'|'375'|'376'|'562'|'563'|'7822'|'7823'|'7833'|'7922'|'7923'|'7924'|'7925'|'7926'|'7927'|'7928'|'7929') REPLY='y' ;;
    '270'|'271'|'7690'|'7691'|'7692'|'7693'|'7694'|'7695'|'7696'|'7697'|'7698'|'7699') REPLY='d' ;;
    '284'|'285'|'286'|'287'|'288'|'289'|'290'|'291'|'486'|'487'|'500'|'501'|'7712'|'7713') REPLY='g' ;;
    '292'|'293'|'542'|'543'|'7714'|'7715'|'7716'|'7717'|'7718'|'7719'|'7720'|'7721'|'7722'|'7723'|'7830') REPLY='h' ;;
    '308'|'309'|'496') REPLY='j' ;;
    '310'|'311'|'488'|'489'|'7728'|'7729'|'7730'|'7731'|'7732'|'7733') REPLY='k' ;;
    '313'|'314'|'315'|'316'|'317'|'318'|'7734'|'7735'|'7736'|'7737'|'7738'|'7739'|'7740'|'7741') REPLY='l' ;;
    '340'|'341'|'342'|'343'|'344'|'345'|'528'|'529'|'530'|'531'|'7768'|'7769'|'7770'|'7771'|'7772'|'7773'|'7774'|'7775') REPLY='r' ;;
    '346'|'347'|'348'|'349'|'350'|'351'|'352'|'353'|'536'|'537'|'7776'|'7777'|'7778'|'7779'|'7780'|'7781'|'7782'|'7783'|'7784'|'7785') REPLY='s' ;;
    '354'|'355'|'356'|'357'|'538'|'539'|'7786'|'7787'|'7788'|'7789'|'7790'|'7791'|'7792'|'7793'|'7831') REPLY='t' ;;
    '372'|'373'|'7808'|'7809'|'7810'|'7811'|'7812'|'7813'|'7814'|'7815'|'7816'|'7817'|'7832') REPLY='w' ;;
    '377'|'378'|'379'|'380'|'381'|'382'|'7824'|'7825'|'7826'|'7827'|'7828'|'7829') REPLY='z' ;;
    '482'|'483'|'508'|'509') REPLY='æ' ;;
    '494'|'495') REPLY='ʒ' ;;
    '510'|'511') REPLY='ø' ;;
    '894') REPLY=';' ;;
    '902'|'940'|'7936'|'7937'|'7938'|'7939'|'7940'|'7941'|'7942'|'7943'|'7944'|'7945'|'7946'|'7947'|'7948'|'7949'|'7950'|'7951'|'8048'|'8049'|'8064'|'8065'|'8066'|'8067'|'8068'|'8069'|'8070'|'8071'|'8072'|'8073'|'8074'|'8075'|'8076'|'8077'|'8078'|'8079'|'8112'|'8113'|'8114'|'8115'|'8116'|'8118'|'8119'|'8120'|'8121'|'8122'|'8123'|'8124') REPLY='α' ;;
    '903') REPLY='' ;;
    '904'|'941'|'7952'|'7953'|'7954'|'7955'|'7956'|'7957'|'7960'|'7961'|'7962'|'7963'|'7964'|'7965'|'8050'|'8051'|'8136'|'8137') REPLY='ε' ;;
    '905'|'942'|'7968'|'7969'|'7970'|'7971'|'7972'|'7973'|'7974'|'7975'|'7976'|'7977'|'7978'|'7979'|'7980'|'7981'|'7982'|'7983'|'8052'|'8053'|'8080'|'8081'|'8082'|'8083'|'8084'|'8085'|'8086'|'8087'|'8088'|'8089'|'8090'|'8091'|'8092'|'8093'|'8094'|'8095'|'8130'|'8131'|'8132'|'8134'|'8135'|'8138'|'8139'|'8140') REPLY='η' ;;
    '906'|'912'|'938'|'943'|'970'|'7984'|'7985'|'7986'|'7987'|'7988'|'7989'|'7990'|'7991'|'7992'|'7993'|'7994'|'7995'|'7996'|'7997'|'7998'|'7999'|'8054'|'8055'|'8126'|'8144'|'8145'|'8146'|'8147'|'8150'|'8151'|'8152'|'8153'|'8154'|'8155') REPLY='ι' ;;
    '908'|'972'|'8000'|'8001'|'8002'|'8003'|'8004'|'8005'|'8008'|'8009'|'8010'|'8011'|'8012'|'8013'|'8056'|'8057'|'8184'|'8185') REPLY='ο' ;;
    '910'|'939'|'944'|'971'|'973'|'8016'|'8017'|'8018'|'8019'|'8020'|'8021'|'8022'|'8023'|'8025'|'8027'|'8029'|'8031'|'8058'|'8059'|'8160'|'8161'|'8162'|'8163'|'8166'|'8167'|'8168'|'8169'|'8170'|'8171') REPLY='υ' ;;
    '911'|'974'|'8032'|'8033'|'8034'|'8035'|'8036'|'8037'|'8038'|'8039'|'8040'|'8041'|'8042'|'8043'|'8044'|'8045'|'8046'|'8047'|'8060'|'8061'|'8096'|'8097'|'8098'|'8099'|'8100'|'8101'|'8102'|'8103'|'8104'|'8105'|'8106'|'8107'|'8108'|'8109'|'8110'|'8111'|'8178'|'8179'|'8180'|'8182'|'8183'|'8186'|'8187'|'8188') REPLY='ω' ;;
    '979'|'980') REPLY='ϒ' ;;
    '1024'|'1025'|'1104'|'1105'|'1238'|'1239') REPLY='е' ;;
    '1027'|'1107') REPLY='г' ;;
    '1031'|'1111') REPLY='і' ;;
    '1036'|'1116') REPLY='к' ;;
    '1037'|'1049'|'1081'|'1117'|'1250'|'1251'|'1252'|'1253') REPLY='и' ;;
    '1038'|'1118'|'1262'|'1263'|'1264'|'1265'|'1266'|'1267') REPLY='у' ;;
    '1142'|'1143') REPLY='ѵ' ;;
    '1217'|'1218'|'1244'|'1245') REPLY='ж' ;;
    '1232'|'1233'|'1234'|'1235') REPLY='а' ;;
    '1242'|'1243') REPLY='ә' ;;
    '1246'|'1247') REPLY='з' ;;
    '1254'|'1255') REPLY='о' ;;
    '1258'|'1259') REPLY='ө' ;;
    '1260'|'1261') REPLY='э' ;;
    '1268'|'1269') REPLY='ч' ;;
    '1272'|'1273') REPLY='ы' ;;
    '1570') REPLY='آ' ;;
    '1571') REPLY='أ' ;;
    '1572') REPLY='ؤ' ;;
    '1573') REPLY='إ' ;;
    '1574') REPLY='ئ' ;;
    '1728') REPLY='ۀ' ;;
    '1730') REPLY='ۂ' ;;
    '1747') REPLY='ۓ' ;;
    '2345') REPLY='न' ;;
    '2353') REPLY='र' ;;
    '2356') REPLY='ळ' ;;
    '2392') REPLY='क' ;;
    '2393') REPLY='ख' ;;
    '2394') REPLY='ग' ;;
    '2395') REPLY='ज' ;;
    '2396') REPLY='ड' ;;
    '2397') REPLY='ढ' ;;
    '2398') REPLY='फ' ;;
    '2399') REPLY='य' ;;
    '2507') REPLY='ো' ;;
    '2508') REPLY='ৌ' ;;
    '2524') REPLY='ড' ;;
    '2525') REPLY='ঢ' ;;
    '2527') REPLY='য' ;;
    '2611') REPLY='ਲ' ;;
    '2614') REPLY='ਸ' ;;
    '2649') REPLY='ਖ' ;;
    '2650') REPLY='ਗ' ;;
    '2651') REPLY='ਜ' ;;
    '2654') REPLY='ਫ' ;;
    '2888') REPLY='ୈ' ;;
    '2891') REPLY='ୋ' ;;
    '2892') REPLY='ୌ' ;;
    '2908') REPLY='ଡ' ;;
    '2909') REPLY='ଢ' ;;
    '2964') REPLY='ஔ' ;;
    '3018') REPLY='ொ' ;;
    '3019') REPLY='ோ' ;;
    '3020') REPLY='ௌ' ;;
    '3144') REPLY='ై' ;;
    '3264') REPLY='ೀ' ;;
    '3271') REPLY='ೇ' ;;
    '3272') REPLY='ೈ' ;;
    '3274') REPLY='ೊ' ;;
    '3275') REPLY='ೋ' ;;
    '3402') REPLY='ൊ' ;;
    '3403') REPLY='ോ' ;;
    '3404') REPLY='ൌ' ;;
    '3546') REPLY='ෙ' ;;
    '3548'|'3549') REPLY='ො' ;;
    '3550') REPLY='ෞ' ;;
    '3907') REPLY='གྷ' ;;
    '3917') REPLY='ཌྷ' ;;
    '3922') REPLY='དྷ' ;;
    '3927') REPLY='བྷ' ;;
    '3932') REPLY='ཛྷ' ;;
    '3945') REPLY='ཀྵ' ;;
    '3955') REPLY='ཱི' ;;
    '3957') REPLY='ཱུ' ;;
    '3958') REPLY='ྲྀ' ;;
    '3960') REPLY='ླྀ' ;;
    '3969') REPLY='ཱྀ' ;;
    '3987') REPLY='ྒྷ' ;;
    '3997') REPLY='ྜྷ' ;;
    '4002') REPLY='ྡྷ' ;;
    '4007') REPLY='ྦྷ' ;;
    '4012') REPLY='ྫྷ' ;;
    '4025') REPLY='ྐྵ' ;;
    '4134') REPLY='ဦ' ;;
    '6918') REPLY='ᬆ' ;;
    '6920') REPLY='ᬈ' ;;
    '6922') REPLY='ᬊ' ;;
    '6924') REPLY='ᬌ' ;;
    '6926') REPLY='ᬎ' ;;
    '6930') REPLY='ᬒ' ;;
    '6971') REPLY='ᬻ' ;;
    '6973') REPLY='ᬽ' ;;
    '6976') REPLY='ᭀ' ;;
    '6977') REPLY='ᭁ' ;;
    '6979') REPLY='ᭃ' ;;
    '7682'|'7683'|'7684'|'7685'|'7686'|'7687') REPLY='b' ;;
    '7710'|'7711') REPLY='f' ;;
    '7742'|'7743'|'7744'|'7745'|'7746'|'7747') REPLY='m' ;;
    '7764'|'7765'|'7766'|'7767') REPLY='p' ;;
    '7804'|'7805'|'7806'|'7807') REPLY='v' ;;
    '7818'|'7819'|'7820'|'7821') REPLY='x' ;;
    '7835') REPLY='ſ' ;;
    '8164'|'8165'|'8172') REPLY='ρ' ;;
    '8192') REPLY=' ' ;;
    '8193') REPLY=' ' ;;
    '8602') REPLY='←' ;;
    '8603') REPLY='→' ;;
    '8622') REPLY='↔' ;;
    '8653') REPLY='⇐' ;;
    '8654') REPLY='⇔' ;;
    '8655') REPLY='⇒' ;;
    '8708') REPLY='∃' ;;
    '8713') REPLY='∈' ;;
    '8716') REPLY='∋' ;;
    '8740') REPLY='∣' ;;
    '8742') REPLY='∥' ;;
    '8769') REPLY='∼' ;;
    '8772') REPLY='≃' ;;
    '8775') REPLY='≅' ;;
    '8777') REPLY='≈' ;;
    '8800') REPLY='=' ;;
    '8802') REPLY='≡' ;;
    '8813') REPLY='≍' ;;
    '8814') REPLY='<' ;;
    '8815') REPLY='>' ;;
    '8816') REPLY='≤' ;;
    '8817') REPLY='≥' ;;
    '8820') REPLY='≲' ;;
    '8821') REPLY='≳' ;;
    '8824') REPLY='≶' ;;
    '8825') REPLY='≷' ;;
    '8832') REPLY='≺' ;;
    '8833') REPLY='≻' ;;
    '8836') REPLY='⊂' ;;
    '8837') REPLY='⊃' ;;
    '8840') REPLY='⊆' ;;
    '8841') REPLY='⊇' ;;
    '8876') REPLY='⊢' ;;
    '8877') REPLY='⊨' ;;
    '8878') REPLY='⊩' ;;
    '8879') REPLY='⊫' ;;
    '8928') REPLY='≼' ;;
    '8929') REPLY='≽' ;;
    '8930') REPLY='⊑' ;;
    '8931') REPLY='⊒' ;;
    '8938') REPLY='⊲' ;;
    '8939') REPLY='⊳' ;;
    '8940') REPLY='⊴' ;;
    '8941') REPLY='⊵' ;;
    '9001') REPLY='〈' ;;
    '9002') REPLY='〉' ;;
    '10972') REPLY='⫝' ;;
    '12364') REPLY='か' ;;
    '12366') REPLY='き' ;;
    '12368') REPLY='く' ;;
    '12370') REPLY='け' ;;
    '12372') REPLY='こ' ;;
    '12374') REPLY='さ' ;;
    '12376') REPLY='し' ;;
    '12378') REPLY='す' ;;
    '12380') REPLY='せ' ;;
    '12382') REPLY='そ' ;;
    '12384') REPLY='た' ;;
    '12386') REPLY='ち' ;;
    '12389') REPLY='つ' ;;
    '12391') REPLY='て' ;;
    '12393') REPLY='と' ;;
    '12400'|'12401') REPLY='は' ;;
    '12403'|'12404') REPLY='ひ' ;;
    '12406'|'12407') REPLY='ふ' ;;
    '12409'|'12410') REPLY='へ' ;;
    '12412'|'12413') REPLY='ほ' ;;
    '12436') REPLY='う' ;;
    '12446') REPLY='ゝ' ;;
    '12460') REPLY='カ' ;;
    '12462') REPLY='キ' ;;
    '12464') REPLY='ク' ;;
    '12466') REPLY='ケ' ;;
    '12468') REPLY='コ' ;;
    '12470') REPLY='サ' ;;
    '12472') REPLY='シ' ;;
    '12474') REPLY='ス' ;;
    '12476') REPLY='セ' ;;
    '12478') REPLY='ソ' ;;
    '12480') REPLY='タ' ;;
    '12482') REPLY='チ' ;;
    '12485') REPLY='ツ' ;;
    '12487') REPLY='テ' ;;
    '12489') REPLY='ト' ;;
    '12496'|'12497') REPLY='ハ' ;;
    '12499'|'12500') REPLY='ヒ' ;;
    '12502'|'12503') REPLY='フ' ;;
    '12505'|'12506') REPLY='ヘ' ;;
    '12508'|'12509') REPLY='ホ' ;;
    '12532') REPLY='ウ' ;;
    '12535') REPLY='ワ' ;;
    '12536') REPLY='ヰ' ;;
    '12537') REPLY='ヱ' ;;
    '12538') REPLY='ヲ' ;;
    '12542') REPLY='ヽ' ;;
    '63744') REPLY='豈' ;;
    '63745') REPLY='更' ;;
    '63746') REPLY='車' ;;
    '63747') REPLY='賈' ;;
    '63748') REPLY='滑' ;;
    '63749') REPLY='串' ;;
    '63750') REPLY='句' ;;
    '63751'|'63752'|'64206') REPLY='龜' ;;
    '63753') REPLY='契' ;;
    '63754') REPLY='金' ;;
    '63755') REPLY='喇' ;;
    '63756') REPLY='奈' ;;
    '63757'|'194737') REPLY='懶' ;;
    '63758') REPLY='癩' ;;
    '63759') REPLY='羅' ;;
    '63760') REPLY='蘿' ;;
    '63761') REPLY='螺' ;;
    '63762') REPLY='裸' ;;
    '63763') REPLY='邏' ;;
    '63764'|'63836'|'63935') REPLY='樂' ;;
    '63765') REPLY='洛' ;;
    '63766') REPLY='烙' ;;
    '63767') REPLY='珞' ;;
    '63768') REPLY='落' ;;
    '63769') REPLY='酪' ;;
    '63770') REPLY='駱' ;;
    '63771') REPLY='亂' ;;
    '63772') REPLY='卵' ;;
    '63773') REPLY='欄' ;;
    '63774') REPLY='爛' ;;
    '63775') REPLY='蘭' ;;
    '63776') REPLY='鸞' ;;
    '63777') REPLY='嵐' ;;
    '63778') REPLY='濫' ;;
    '63779') REPLY='藍' ;;
    '63780') REPLY='襤' ;;
    '63781') REPLY='拉' ;;
    '63782') REPLY='臘' ;;
    '63783') REPLY='蠟' ;;
    '63784'|'194702') REPLY='廊' ;;
    '63785'|'64146'|'194776') REPLY='朗' ;;
    '63786') REPLY='浪' ;;
    '63787') REPLY='狼' ;;
    '63788') REPLY='郎' ;;
    '63789') REPLY='來' ;;
    '63790') REPLY='冷' ;;
    '63791') REPLY='勞' ;;
    '63792') REPLY='擄' ;;
    '63793') REPLY='櫓' ;;
    '63794') REPLY='爐' ;;
    '63795') REPLY='盧' ;;
    '63796') REPLY='老' ;;
    '63797') REPLY='蘆' ;;
    '63798'|'194996') REPLY='虜' ;;
    '63799') REPLY='路' ;;
    '63800') REPLY='露' ;;
    '63801') REPLY='魯' ;;
    '63802') REPLY='鷺' ;;
    '63803'|'194895') REPLY='碌' ;;
    '63804') REPLY='祿' ;;
    '63805') REPLY='綠' ;;
    '63806') REPLY='菉' ;;
    '63807') REPLY='錄' ;;
    '63808') REPLY='鹿' ;;
    '63809') REPLY='論' ;;
    '63810') REPLY='壟' ;;
    '63811') REPLY='弄' ;;
    '63812') REPLY='籠' ;;
    '63813') REPLY='聾' ;;
    '63814') REPLY='牢' ;;
    '63815') REPLY='磊' ;;
    '63816') REPLY='賂' ;;
    '63817') REPLY='雷' ;;
    '63818') REPLY='壘' ;;
    '63819') REPLY='屢' ;;
    '63820') REPLY='樓' ;;
    '63821') REPLY='淚' ;;
    '63822') REPLY='漏' ;;
    '63823') REPLY='累' ;;
    '63824') REPLY='縷' ;;
    '63825') REPLY='陋' ;;
    '63826') REPLY='勒' ;;
    '63827') REPLY='肋' ;;
    '63828') REPLY='凜' ;;
    '63829') REPLY='凌' ;;
    '63830') REPLY='稜' ;;
    '63831') REPLY='綾' ;;
    '63832') REPLY='菱' ;;
    '63833') REPLY='陵' ;;
    '63834') REPLY='讀' ;;
    '63835') REPLY='拏' ;;
    '63837'|'64189') REPLY='諾' ;;
    '63838') REPLY='丹' ;;
    '63839'|'63914'|'194671') REPLY='寧' ;;
    '63840') REPLY='怒' ;;
    '63841'|'63963') REPLY='率' ;;
    '63842'|'194872') REPLY='異' ;;
    '63843'|'194603') REPLY='北' ;;
    '63844') REPLY='磻' ;;
    '63845') REPLY='便' ;;
    '63846') REPLY='復' ;;
    '63847') REPLY='不' ;;
    '63848') REPLY='泌' ;;
    '63849') REPLY='數' ;;
    '63850') REPLY='索' ;;
    '63851') REPLY='參' ;;
    '63852') REPLY='塞' ;;
    '63853') REPLY='省' ;;
    '63854') REPLY='葉' ;;
    '63855'|'63905') REPLY='說' ;;
    '63856'|'64150'|'194805') REPLY='殺' ;;
    '63857') REPLY='辰' ;;
    '63858') REPLY='沈' ;;
    '63859') REPLY='拾' ;;
    '63860'|'194968') REPLY='若' ;;
    '63861') REPLY='掠' ;;
    '63862') REPLY='略' ;;
    '63863') REPLY='亮' ;;
    '63864') REPLY='兩' ;;
    '63865') REPLY='凉' ;;
    '63866') REPLY='梁' ;;
    '63867') REPLY='糧' ;;
    '63868') REPLY='良' ;;
    '63869') REPLY='諒' ;;
    '63870') REPLY='量' ;;
    '63871') REPLY='勵' ;;
    '63872') REPLY='呂' ;;
    '63873') REPLY='女' ;;
    '63874') REPLY='廬' ;;
    '63875') REPLY='旅' ;;
    '63876') REPLY='濾' ;;
    '63877') REPLY='礪' ;;
    '63878') REPLY='閭' ;;
    '63879') REPLY='驪' ;;
    '63880') REPLY='麗' ;;
    '63881') REPLY='黎' ;;
    '63882') REPLY='力' ;;
    '63883') REPLY='曆' ;;
    '63884') REPLY='歷' ;;
    '63885') REPLY='轢' ;;
    '63886') REPLY='年' ;;
    '63887') REPLY='憐' ;;
    '63888') REPLY='戀' ;;
    '63889') REPLY='撚' ;;
    '63890') REPLY='漣' ;;
    '63891') REPLY='煉' ;;
    '63892') REPLY='璉' ;;
    '63893') REPLY='秊' ;;
    '63894'|'64087'|'64176') REPLY='練' ;;
    '63895') REPLY='聯' ;;
    '63896') REPLY='輦' ;;
    '63897') REPLY='蓮' ;;
    '63898') REPLY='連' ;;
    '63899') REPLY='鍊' ;;
    '63900') REPLY='列' ;;
    '63901') REPLY='劣' ;;
    '63902') REPLY='咽' ;;
    '63903') REPLY='烈' ;;
    '63904') REPLY='裂' ;;
    '63906') REPLY='廉' ;;
    '63907') REPLY='念' ;;
    '63908') REPLY='捻' ;;
    '63909') REPLY='殮' ;;
    '63910') REPLY='簾' ;;
    '63911') REPLY='獵' ;;
    '63912') REPLY='令' ;;
    '63913') REPLY='囹' ;;
    '63915') REPLY='嶺' ;;
    '63916') REPLY='怜' ;;
    '63917') REPLY='玲' ;;
    '63918') REPLY='瑩' ;;
    '63919') REPLY='羚' ;;
    '63920') REPLY='聆' ;;
    '63921') REPLY='鈴' ;;
    '63922') REPLY='零' ;;
    '63923') REPLY='靈' ;;
    '63924') REPLY='領' ;;
    '63925') REPLY='例' ;;
    '63926') REPLY='禮' ;;
    '63927') REPLY='醴' ;;
    '63928') REPLY='隸' ;;
    '63929') REPLY='惡' ;;
    '63930') REPLY='了' ;;
    '63931') REPLY='僚' ;;
    '63932') REPLY='寮' ;;
    '63933') REPLY='尿' ;;
    '63934') REPLY='料' ;;
    '63936') REPLY='燎' ;;
    '63937') REPLY='療' ;;
    '63938') REPLY='蓼' ;;
    '63939') REPLY='遼' ;;
    '63940') REPLY='龍' ;;
    '63941') REPLY='暈' ;;
    '63942') REPLY='阮' ;;
    '63943') REPLY='劉' ;;
    '63944') REPLY='杻' ;;
    '63945') REPLY='柳' ;;
    '63946'|'64151'|'194818') REPLY='流' ;;
    '63947') REPLY='溜' ;;
    '63948') REPLY='琉' ;;
    '63949') REPLY='留' ;;
    '63950') REPLY='硫' ;;
    '63951') REPLY='紐' ;;
    '63952') REPLY='類' ;;
    '63953') REPLY='六' ;;
    '63954') REPLY='戮' ;;
    '63955') REPLY='陸' ;;
    '63956') REPLY='倫' ;;
    '63957') REPLY='崙' ;;
    '63958') REPLY='淪' ;;
    '63959') REPLY='輪' ;;
    '63960') REPLY='律' ;;
    '63961') REPLY='慄' ;;
    '63962') REPLY='栗' ;;
    '63964') REPLY='隆' ;;
    '63965') REPLY='利' ;;
    '63966') REPLY='吏' ;;
    '63967') REPLY='履' ;;
    '63968') REPLY='易' ;;
    '63969') REPLY='李' ;;
    '63970') REPLY='梨' ;;
    '63971') REPLY='泥' ;;
    '63972') REPLY='理' ;;
    '63973') REPLY='痢' ;;
    '63974') REPLY='罹' ;;
    '63975') REPLY='裏' ;;
    '63976') REPLY='裡' ;;
    '63977') REPLY='里' ;;
    '63978') REPLY='離' ;;
    '63979') REPLY='匿' ;;
    '63980') REPLY='溺' ;;
    '63981') REPLY='吝' ;;
    '63982') REPLY='燐' ;;
    '63983') REPLY='璘' ;;
    '63984') REPLY='藺' ;;
    '63985') REPLY='隣' ;;
    '63986') REPLY='鱗' ;;
    '63987') REPLY='麟' ;;
    '63988') REPLY='林' ;;
    '63989') REPLY='淋' ;;
    '63990') REPLY='臨' ;;
    '63991') REPLY='立' ;;
    '63992') REPLY='笠' ;;
    '63993') REPLY='粒' ;;
    '63994') REPLY='狀' ;;
    '63995') REPLY='炙' ;;
    '63996') REPLY='識' ;;
    '63997') REPLY='什' ;;
    '63998') REPLY='茶' ;;
    '63999') REPLY='刺' ;;
    '64000'|'194640') REPLY='切' ;;
    '64001') REPLY='度' ;;
    '64002') REPLY='拓' ;;
    '64003') REPLY='糖' ;;
    '64004') REPLY='宅' ;;
    '64005') REPLY='洞' ;;
    '64006') REPLY='暴' ;;
    '64007') REPLY='輻' ;;
    '64008') REPLY='行' ;;
    '64009') REPLY='降' ;;
    '64010') REPLY='見' ;;
    '64011') REPLY='廓' ;;
    '64012') REPLY='兀' ;;
    '64013') REPLY='嗀' ;;
    '64016'|'64124') REPLY='塚' ;;
    '64018'|'64145') REPLY='晴' ;;
    '64021') REPLY='凞' ;;
    '64022'|'64160') REPLY='猪' ;;
    '64023'|'64166') REPLY='益' ;;
    '64024') REPLY='礼' ;;
    '64025') REPLY='神' ;;
    '64026') REPLY='祥' ;;
    '64027'|'194902') REPLY='福' ;;
    '64028'|'64200') REPLY='靖' ;;
    '64029') REPLY='精' ;;
    '64030') REPLY='羽' ;;
    '64032') REPLY='蘒' ;;
    '64034'|'64186') REPLY='諸' ;;
    '64037'|'64103') REPLY='逸' ;;
    '64038') REPLY='都' ;;
    '64042') REPLY='飯' ;;
    '64043') REPLY='飼' ;;
    '64044') REPLY='館' ;;
    '64045') REPLY='鶴' ;;
    '64046') REPLY='郞' ;;
    '64047') REPLY='隷' ;;
    '64048'|'194565') REPLY='侮' ;;
    '64049'|'194570') REPLY='僧' ;;
    '64050'|'194574') REPLY='免' ;;
    '64051'|'194598') REPLY='勉' ;;
    '64052'|'194599') REPLY='勤' ;;
    '64053'|'194605') REPLY='卑' ;;
    '64054'|'64120') REPLY='喝' ;;
    '64055'|'194636') REPLY='嘆' ;;
    '64056') REPLY='器' ;;
    '64057') REPLY='塀' ;;
    '64058') REPLY='墨' ;;
    '64059') REPLY='層' ;;
    '64060'|'194680') REPLY='屮' ;;
    '64061'|'194723') REPLY='悔' ;;
    '64062') REPLY='慨' ;;
    '64063'|'64137'|'194731') REPLY='憎' ;;
    '64064'|'64139'|'194736') REPLY='懲' ;;
    '64065'|'194760') REPLY='敏' ;;
    '64066') REPLY='既' ;;
    '64067'|'194767') REPLY='暑' ;;
    '64068'|'194786') REPLY='梅' ;;
    '64069'|'194817') REPLY='海' ;;
    '64070') REPLY='渚' ;;
    '64071'|'64154') REPLY='漢' ;;
    '64072'|'64156') REPLY='煮' ;;
    '64073') REPLY='爫' ;;
    '64074') REPLY='琢' ;;
    '64075') REPLY='碑' ;;
    '64076') REPLY='社' ;;
    '64077') REPLY='祉' ;;
    '64078') REPLY='祈' ;;
    '64079') REPLY='祐' ;;
    '64080'|'194899') REPLY='祖' ;;
    '64081') REPLY='祝' ;;
    '64082') REPLY='禍' ;;
    '64083') REPLY='禎' ;;
    '64084'|'194905') REPLY='穀' ;;
    '64085') REPLY='突' ;;
    '64086'|'64173') REPLY='節' ;;
    '64088') REPLY='縉' ;;
    '64089') REPLY='繁' ;;
    '64090') REPLY='署' ;;
    '64091'|'64178'|'194938') REPLY='者' ;;
    '64092') REPLY='臭' ;;
    '64093'|'64094') REPLY='艹' ;;
    '64095'|'194975') REPLY='著' ;;
    '64096') REPLY='褐' ;;
    '64097'|'64184') REPLY='視' ;;
    '64098'|'64188') REPLY='謁' ;;
    '64099'|'64191') REPLY='謹' ;;
    '64100') REPLY='賓' ;;
    '64101'|'64193') REPLY='贈' ;;
    '64102') REPLY='辶' ;;
    '64104'|'64199') REPLY='難' ;;
    '64105'|'64202') REPLY='響' ;;
    '64106'|'64204') REPLY='頻' ;;
    '64107') REPLY='恵' ;;
    '64108') REPLY='𤋮' ;;
    '64109') REPLY='舘' ;;
    '64112') REPLY='並' ;;
    '64113'|'194587') REPLY='况' ;;
    '64114') REPLY='全' ;;
    '64115') REPLY='侀' ;;
    '64116') REPLY='充' ;;
    '64117') REPLY='冀' ;;
    '64118'|'194597') REPLY='勇' ;;
    '64119'|'194600') REPLY='勺' ;;
    '64121') REPLY='啕' ;;
    '64122'|'194631') REPLY='喙' ;;
    '64123') REPLY='嗢' ;;
    '64125') REPLY='墳' ;;
    '64126') REPLY='奄' ;;
    '64127') REPLY='奔' ;;
    '64128') REPLY='婢' ;;
    '64129') REPLY='嬨' ;;
    '64130') REPLY='廒' ;;
    '64131') REPLY='廙' ;;
    '64132') REPLY='彩' ;;
    '64133') REPLY='徭' ;;
    '64134') REPLY='惘' ;;
    '64135'|'194728') REPLY='慎' ;;
    '64136') REPLY='愈' ;;
    '64138') REPLY='慠' ;;
    '64140') REPLY='戴' ;;
    '64141') REPLY='揄' ;;
    '64142') REPLY='搜' ;;
    '64143') REPLY='摒' ;;
    '64144') REPLY='敖' ;;
    '64147'|'194777') REPLY='望' ;;
    '64148') REPLY='杖' ;;
    '64149') REPLY='歹' ;;
    '64152') REPLY='滛' ;;
    '64153'|'194827') REPLY='滋' ;;
    '64155'|'194836') REPLY='瀞' ;;
    '64157') REPLY='瞧' ;;
    '64158'|'194849') REPLY='爵' ;;
    '64159') REPLY='犯' ;;
    '64161'|'194864') REPLY='瑱' ;;
    '64162') REPLY='甆' ;;
    '64163') REPLY='画' ;;
    '64164') REPLY='瘝' ;;
    '64165') REPLY='瘟' ;;
    '64167') REPLY='盛' ;;
    '64168'|'194880') REPLY='直' ;;
    '64169'|'194888') REPLY='睊' ;;
    '64170') REPLY='着' ;;
    '64171'|'194896') REPLY='磌' ;;
    '64172') REPLY='窱' ;;
    '64174') REPLY='类' ;;
    '64175') REPLY='絛' ;;
    '64177') REPLY='缾' ;;
    '64179') REPLY='荒' ;;
    '64180') REPLY='華' ;;
    '64181'|'195003') REPLY='蝹' ;;
    '64182') REPLY='襁' ;;
    '64183') REPLY='覆' ;;
    '64185') REPLY='調' ;;
    '64187') REPLY='請' ;;
    '64190'|'195024') REPLY='諭' ;;
    '64192'|'195025') REPLY='變' ;;
    '64194'|'195039') REPLY='輸' ;;
    '64195') REPLY='遲' ;;
    '64196') REPLY='醙' ;;
    '64197') REPLY='鉶' ;;
    '64198') REPLY='陼' ;;
    '64201') REPLY='韛' ;;
    '64203'|'195070'|'195071') REPLY='頋' ;;
    '64205'|'195082') REPLY='鬒' ;;
    '64207') REPLY='𢡊' ;;
    '64208') REPLY='𢡄' ;;
    '64209') REPLY='𣏕' ;;
    '64210'|'194791') REPLY='㮝' ;;
    '64211') REPLY='䀘' ;;
    '64212'|'194889') REPLY='䀹' ;;
    '64213') REPLY='𥉉' ;;
    '64214') REPLY='𥳐' ;;
    '64215') REPLY='𧻓' ;;
    '64216') REPLY='齃' ;;
    '64217') REPLY='龎' ;;
    '64285'|'64313') REPLY='י' ;;
    '64287') REPLY='ײ' ;;
    '64298'|'64299'|'64300'|'64301'|'64329') REPLY='ש' ;;
    '64302'|'64303'|'64304') REPLY='א' ;;
    '64305'|'64332') REPLY='ב' ;;
    '64306') REPLY='ג' ;;
    '64307') REPLY='ד' ;;
    '64308') REPLY='ה' ;;
    '64309'|'64331') REPLY='ו' ;;
    '64310') REPLY='ז' ;;
    '64312') REPLY='ט' ;;
    '64314') REPLY='ך' ;;
    '64315'|'64333') REPLY='כ' ;;
    '64316') REPLY='ל' ;;
    '64318') REPLY='מ' ;;
    '64320') REPLY='נ' ;;
    '64321') REPLY='ס' ;;
    '64323') REPLY='ף' ;;
    '64324'|'64334') REPLY='פ' ;;
    '64326') REPLY='צ' ;;
    '64327') REPLY='ק' ;;
    '64328') REPLY='ר' ;;
    '64330') REPLY='ת' ;;
    '67017') REPLY='𐗒' ;;
    '67044') REPLY='𐗚' ;;
    '69786') REPLY='𑂙' ;;
    '69788') REPLY='𑂛' ;;
    '69803') REPLY='𑂥' ;;
    '69934') REPLY='𑄮' ;;
    '69935') REPLY='𑄯' ;;
    '70475') REPLY='𑍋' ;;
    '70476') REPLY='𑍌' ;;
    '70531') REPLY='𑎃' ;;
    '70533') REPLY='𑎅' ;;
    '70542') REPLY='𑎎' ;;
    '70545') REPLY='𑎑' ;;
    '70597') REPLY='𑏅' ;;
    '70599') REPLY='𑏇' ;;
    '70600') REPLY='𑏈' ;;
    '70843') REPLY='𑒻' ;;
    '70844') REPLY='𑒼' ;;
    '70846') REPLY='𑒾' ;;
    '71098') REPLY='𑖺' ;;
    '71099') REPLY='𑖻' ;;
    '71992') REPLY='𑤸' ;;
    '90401') REPLY='𖄡' ;;
    '90402') REPLY='𖄢' ;;
    '90403') REPLY='𖄣' ;;
    '90404') REPLY='𖄤' ;;
    '90405') REPLY='𖄥' ;;
    '90406') REPLY='𖄦' ;;
    '90407') REPLY='𖄧' ;;
    '90408') REPLY='𖄨' ;;
    '93544') REPLY='𖵨' ;;
    '93545') REPLY='𖵩' ;;
    '93546') REPLY='𖵪' ;;
    '119134') REPLY='𝅗𝅥' ;;
    '119135'|'119136'|'119137'|'119138'|'119139'|'119140') REPLY='𝅘𝅥' ;;
    '119227'|'119229'|'119231') REPLY='𝆹𝅥' ;;
    '119228'|'119230'|'119232') REPLY='𝆺𝅥' ;;
    '194560') REPLY='丽' ;;
    '194561') REPLY='丸' ;;
    '194562') REPLY='乁' ;;
    '194563') REPLY='𠄢' ;;
    '194564') REPLY='你' ;;
    '194566') REPLY='侻' ;;
    '194567') REPLY='倂' ;;
    '194568') REPLY='偺' ;;
    '194569') REPLY='備' ;;
    '194571') REPLY='像' ;;
    '194572') REPLY='㒞' ;;
    '194573') REPLY='𠘺' ;;
    '194575') REPLY='兔' ;;
    '194576') REPLY='兤' ;;
    '194577') REPLY='具' ;;
    '194578') REPLY='𠔜' ;;
    '194579') REPLY='㒹' ;;
    '194580') REPLY='內' ;;
    '194581') REPLY='再' ;;
    '194582') REPLY='𠕋' ;;
    '194583') REPLY='冗' ;;
    '194584') REPLY='冤' ;;
    '194585') REPLY='仌' ;;
    '194586') REPLY='冬' ;;
    '194588') REPLY='𩇟' ;;
    '194589') REPLY='凵' ;;
    '194590') REPLY='刃' ;;
    '194591') REPLY='㓟' ;;
    '194592') REPLY='刻' ;;
    '194593') REPLY='剆' ;;
    '194594') REPLY='割' ;;
    '194595') REPLY='剷' ;;
    '194596') REPLY='㔕' ;;
    '194601') REPLY='包' ;;
    '194602') REPLY='匆' ;;
    '194604') REPLY='卉' ;;
    '194606') REPLY='博' ;;
    '194607') REPLY='即' ;;
    '194608') REPLY='卽' ;;
    '194609'|'194610'|'194611') REPLY='卿' ;;
    '194612') REPLY='𠨬' ;;
    '194613') REPLY='灰' ;;
    '194614') REPLY='及' ;;
    '194615') REPLY='叟' ;;
    '194616') REPLY='𠭣' ;;
    '194617') REPLY='叫' ;;
    '194618') REPLY='叱' ;;
    '194619') REPLY='吆' ;;
    '194620') REPLY='咞' ;;
    '194621') REPLY='吸' ;;
    '194622') REPLY='呈' ;;
    '194623') REPLY='周' ;;
    '194624') REPLY='咢' ;;
    '194625') REPLY='哶' ;;
    '194626') REPLY='唐' ;;
    '194627') REPLY='啓' ;;
    '194628') REPLY='啣' ;;
    '194629'|'194630') REPLY='善' ;;
    '194632') REPLY='喫' ;;
    '194633') REPLY='喳' ;;
    '194634') REPLY='嗂' ;;
    '194635') REPLY='圖' ;;
    '194637') REPLY='圗' ;;
    '194638') REPLY='噑' ;;
    '194639') REPLY='噴' ;;
    '194641') REPLY='壮' ;;
    '194642') REPLY='城' ;;
    '194643') REPLY='埴' ;;
    '194644') REPLY='堍' ;;
    '194645') REPLY='型' ;;
    '194646') REPLY='堲' ;;
    '194647') REPLY='報' ;;
    '194648') REPLY='墬' ;;
    '194649') REPLY='𡓤' ;;
    '194650') REPLY='売' ;;
    '194651') REPLY='壷' ;;
    '194652') REPLY='夆' ;;
    '194653') REPLY='多' ;;
    '194654') REPLY='夢' ;;
    '194655') REPLY='奢' ;;
    '194656') REPLY='𡚨' ;;
    '194657') REPLY='𡛪' ;;
    '194658') REPLY='姬' ;;
    '194659') REPLY='娛' ;;
    '194660') REPLY='娧' ;;
    '194661') REPLY='姘' ;;
    '194662') REPLY='婦' ;;
    '194663') REPLY='㛮' ;;
    '194664') REPLY='㛼' ;;
    '194665') REPLY='嬈' ;;
    '194666'|'194667') REPLY='嬾' ;;
    '194668') REPLY='𡧈' ;;
    '194669') REPLY='寃' ;;
    '194670') REPLY='寘' ;;
    '194672') REPLY='寳' ;;
    '194673') REPLY='𡬘' ;;
    '194674') REPLY='寿' ;;
    '194675') REPLY='将' ;;
    '194676') REPLY='当' ;;
    '194677') REPLY='尢' ;;
    '194678') REPLY='㞁' ;;
    '194679') REPLY='屠' ;;
    '194681') REPLY='峀' ;;
    '194682') REPLY='岍' ;;
    '194683') REPLY='𡷤' ;;
    '194684') REPLY='嵃' ;;
    '194685') REPLY='𡷦' ;;
    '194686') REPLY='嵮' ;;
    '194687') REPLY='嵫' ;;
    '194688') REPLY='嵼' ;;
    '194689') REPLY='巡' ;;
    '194690') REPLY='巢' ;;
    '194691') REPLY='㠯' ;;
    '194692') REPLY='巽' ;;
    '194693') REPLY='帨' ;;
    '194694') REPLY='帽' ;;
    '194695') REPLY='幩' ;;
    '194696') REPLY='㡢' ;;
    '194697') REPLY='𢆃' ;;
    '194698') REPLY='㡼' ;;
    '194699') REPLY='庰' ;;
    '194700') REPLY='庳' ;;
    '194701') REPLY='庶' ;;
    '194703') REPLY='𪎒' ;;
    '194704') REPLY='廾' ;;
    '194705'|'194706') REPLY='𢌱' ;;
    '194707'|'194955') REPLY='舁' ;;
    '194708'|'194709') REPLY='弢' ;;
    '194710') REPLY='㣇' ;;
    '194711') REPLY='𣊸' ;;
    '194712') REPLY='𦇚' ;;
    '194713') REPLY='形' ;;
    '194714') REPLY='彫' ;;
    '194715') REPLY='㣣' ;;
    '194716') REPLY='徚' ;;
    '194717') REPLY='忍' ;;
    '194718') REPLY='志' ;;
    '194719') REPLY='忹' ;;
    '194720') REPLY='悁' ;;
    '194721') REPLY='㤺' ;;
    '194722') REPLY='㤜' ;;
    '194724') REPLY='𢛔' ;;
    '194725') REPLY='惇' ;;
    '194726') REPLY='慈' ;;
    '194727'|'194729') REPLY='慌' ;;
    '194730') REPLY='慺' ;;
    '194732') REPLY='憲' ;;
    '194733') REPLY='憤' ;;
    '194734') REPLY='憯' ;;
    '194735') REPLY='懞' ;;
    '194738') REPLY='成' ;;
    '194739') REPLY='戛' ;;
    '194740') REPLY='扝' ;;
    '194741') REPLY='抱' ;;
    '194742') REPLY='拔' ;;
    '194743') REPLY='捐' ;;
    '194744') REPLY='𢬌' ;;
    '194745') REPLY='挽' ;;
    '194746') REPLY='拼' ;;
    '194747') REPLY='捨' ;;
    '194748') REPLY='掃' ;;
    '194749') REPLY='揤' ;;
    '194750') REPLY='𢯱' ;;
    '194751') REPLY='搢' ;;
    '194752') REPLY='揅' ;;
    '194753') REPLY='掩' ;;
    '194754') REPLY='㨮' ;;
    '194755') REPLY='摩' ;;
    '194756') REPLY='摾' ;;
    '194757') REPLY='撝' ;;
    '194758') REPLY='摷' ;;
    '194759') REPLY='㩬' ;;
    '194761') REPLY='敬' ;;
    '194762') REPLY='𣀊' ;;
    '194763') REPLY='旣' ;;
    '194764') REPLY='書' ;;
    '194765') REPLY='晉' ;;
    '194766') REPLY='㬙' ;;
    '194768') REPLY='㬈' ;;
    '194769') REPLY='㫤' ;;
    '194770') REPLY='冒' ;;
    '194771') REPLY='冕' ;;
    '194772') REPLY='最' ;;
    '194773') REPLY='暜' ;;
    '194774') REPLY='肭' ;;
    '194775') REPLY='䏙' ;;
    '194778') REPLY='朡' ;;
    '194779') REPLY='杞' ;;
    '194780') REPLY='杓' ;;
    '194781') REPLY='𣏃' ;;
    '194782') REPLY='㭉' ;;
    '194783') REPLY='柺' ;;
    '194784') REPLY='枅' ;;
    '194785') REPLY='桒' ;;
    '194787') REPLY='𣑭' ;;
    '194788') REPLY='梎' ;;
    '194789') REPLY='栟' ;;
    '194790') REPLY='椔' ;;
    '194792') REPLY='楂' ;;
    '194793') REPLY='榣' ;;
    '194794') REPLY='槪' ;;
    '194795') REPLY='檨' ;;
    '194796') REPLY='𣚣' ;;
    '194797') REPLY='櫛' ;;
    '194798') REPLY='㰘' ;;
    '194799') REPLY='次' ;;
    '194800') REPLY='𣢧' ;;
    '194801') REPLY='歔' ;;
    '194802') REPLY='㱎' ;;
    '194803') REPLY='歲' ;;
    '194804') REPLY='殟' ;;
    '194806') REPLY='殻' ;;
    '194807') REPLY='𣪍' ;;
    '194808') REPLY='𡴋' ;;
    '194809') REPLY='𣫺' ;;
    '194810') REPLY='汎' ;;
    '194811') REPLY='𣲼' ;;
    '194812') REPLY='沿' ;;
    '194813') REPLY='泍' ;;
    '194814') REPLY='汧' ;;
    '194815') REPLY='洖' ;;
    '194816') REPLY='派' ;;
    '194819') REPLY='浩' ;;
    '194820') REPLY='浸' ;;
    '194821') REPLY='涅' ;;
    '194822') REPLY='𣴞' ;;
    '194823') REPLY='洴' ;;
    '194824') REPLY='港' ;;
    '194825') REPLY='湮' ;;
    '194826') REPLY='㴳' ;;
    '194828') REPLY='滇' ;;
    '194829') REPLY='𣻑' ;;
    '194830') REPLY='淹' ;;
    '194831') REPLY='潮' ;;
    '194832') REPLY='𣽞' ;;
    '194833') REPLY='𣾎' ;;
    '194834') REPLY='濆' ;;
    '194835') REPLY='瀹' ;;
    '194837') REPLY='瀛' ;;
    '194838') REPLY='㶖' ;;
    '194839') REPLY='灊' ;;
    '194840') REPLY='災' ;;
    '194841') REPLY='灷' ;;
    '194842') REPLY='炭' ;;
    '194843') REPLY='𠔥' ;;
    '194844') REPLY='煅' ;;
    '194845') REPLY='𤉣' ;;
    '194846') REPLY='熜' ;;
    '194847') REPLY='𤎫' ;;
    '194848') REPLY='爨' ;;
    '194850') REPLY='牐' ;;
    '194851') REPLY='𤘈' ;;
    '194852') REPLY='犀' ;;
    '194853') REPLY='犕' ;;
    '194854') REPLY='𤜵' ;;
    '194855') REPLY='𤠔' ;;
    '194856') REPLY='獺' ;;
    '194857') REPLY='王' ;;
    '194858') REPLY='㺬' ;;
    '194859') REPLY='玥' ;;
    '194860'|'194861') REPLY='㺸' ;;
    '194862') REPLY='瑇' ;;
    '194863') REPLY='瑜' ;;
    '194865') REPLY='璅' ;;
    '194866') REPLY='瓊' ;;
    '194867') REPLY='㼛' ;;
    '194868') REPLY='甤' ;;
    '194869') REPLY='𤰶' ;;
    '194870') REPLY='甾' ;;
    '194871') REPLY='𤲒' ;;
    '194873') REPLY='𢆟' ;;
    '194874') REPLY='瘐' ;;
    '194875') REPLY='𤾡' ;;
    '194876') REPLY='𤾸' ;;
    '194877') REPLY='𥁄' ;;
    '194878') REPLY='㿼' ;;
    '194879') REPLY='䀈' ;;
    '194881') REPLY='𥃳' ;;
    '194882') REPLY='𥃲' ;;
    '194883') REPLY='𥄙' ;;
    '194884') REPLY='𥄳' ;;
    '194885') REPLY='眞' ;;
    '194886'|'194887') REPLY='真' ;;
    '194890') REPLY='瞋' ;;
    '194891') REPLY='䁆' ;;
    '194892') REPLY='䂖' ;;
    '194893') REPLY='𥐝' ;;
    '194894') REPLY='硎' ;;
    '194897') REPLY='䃣' ;;
    '194898') REPLY='𥘦' ;;
    '194900') REPLY='𥚚' ;;
    '194901') REPLY='𥛅' ;;
    '194903') REPLY='秫' ;;
    '194904') REPLY='䄯' ;;
    '194906') REPLY='穊' ;;
    '194907') REPLY='穏' ;;
    '194908') REPLY='𥥼' ;;
    '194909'|'194910') REPLY='𥪧' ;;
    '194911') REPLY='竮' ;;
    '194912') REPLY='䈂' ;;
    '194913') REPLY='𥮫' ;;
    '194914') REPLY='篆' ;;
    '194915') REPLY='築' ;;
    '194916') REPLY='䈧' ;;
    '194917') REPLY='𥲀' ;;
    '194918') REPLY='糒' ;;
    '194919') REPLY='䊠' ;;
    '194920') REPLY='糨' ;;
    '194921') REPLY='糣' ;;
    '194922') REPLY='紀' ;;
    '194923') REPLY='𥾆' ;;
    '194924') REPLY='絣' ;;
    '194925') REPLY='䌁' ;;
    '194926') REPLY='緇' ;;
    '194927') REPLY='縂' ;;
    '194928') REPLY='繅' ;;
    '194929') REPLY='䌴' ;;
    '194930') REPLY='𦈨' ;;
    '194931') REPLY='𦉇' ;;
    '194932') REPLY='䍙' ;;
    '194933') REPLY='𦋙' ;;
    '194934') REPLY='罺' ;;
    '194935') REPLY='𦌾' ;;
    '194936') REPLY='羕' ;;
    '194937') REPLY='翺' ;;
    '194939') REPLY='𦓚' ;;
    '194940') REPLY='𦔣' ;;
    '194941') REPLY='聠' ;;
    '194942') REPLY='𦖨' ;;
    '194943') REPLY='聰' ;;
    '194944') REPLY='𣍟' ;;
    '194945') REPLY='䏕' ;;
    '194946') REPLY='育' ;;
    '194947') REPLY='脃' ;;
    '194948') REPLY='䐋' ;;
    '194949') REPLY='脾' ;;
    '194950') REPLY='媵' ;;
    '194951') REPLY='𦞧' ;;
    '194952') REPLY='𦞵' ;;
    '194953') REPLY='𣎓' ;;
    '194954') REPLY='𣎜' ;;
    '194956') REPLY='舄' ;;
    '194957') REPLY='辞' ;;
    '194958') REPLY='䑫' ;;
    '194959') REPLY='芑' ;;
    '194960') REPLY='芋' ;;
    '194961') REPLY='芝' ;;
    '194962') REPLY='劳' ;;
    '194963') REPLY='花' ;;
    '194964') REPLY='芳' ;;
    '194965') REPLY='芽' ;;
    '194966') REPLY='苦' ;;
    '194967') REPLY='𦬼' ;;
    '194969') REPLY='茝' ;;
    '194970') REPLY='荣' ;;
    '194971') REPLY='莭' ;;
    '194972') REPLY='茣' ;;
    '194973') REPLY='莽' ;;
    '194974') REPLY='菧' ;;
    '194976') REPLY='荓' ;;
    '194977') REPLY='菊' ;;
    '194978') REPLY='菌' ;;
    '194979') REPLY='菜' ;;
    '194980') REPLY='𦰶' ;;
    '194981') REPLY='𦵫' ;;
    '194982') REPLY='𦳕' ;;
    '194983') REPLY='䔫' ;;
    '194984') REPLY='蓱' ;;
    '194985') REPLY='蓳' ;;
    '194986') REPLY='蔖' ;;
    '194987') REPLY='𧏊' ;;
    '194988') REPLY='蕤' ;;
    '194989') REPLY='𦼬' ;;
    '194990') REPLY='䕝' ;;
    '194991') REPLY='䕡' ;;
    '194992') REPLY='𦾱' ;;
    '194993') REPLY='𧃒' ;;
    '194994') REPLY='䕫' ;;
    '194995') REPLY='虐' ;;
    '194997') REPLY='虧' ;;
    '194998') REPLY='虩' ;;
    '194999') REPLY='蚩' ;;
    '195000') REPLY='蚈' ;;
    '195001') REPLY='蜎' ;;
    '195002') REPLY='蛢' ;;
    '195004') REPLY='蜨' ;;
    '195005') REPLY='蝫' ;;
    '195006') REPLY='螆' ;;
    '195007') REPLY='䗗' ;;
    '195008') REPLY='蟡' ;;
    '195009') REPLY='蠁' ;;
    '195010') REPLY='䗹' ;;
    '195011') REPLY='衠' ;;
    '195012') REPLY='衣' ;;
    '195013') REPLY='𧙧' ;;
    '195014') REPLY='裗' ;;
    '195015') REPLY='裞' ;;
    '195016') REPLY='䘵' ;;
    '195017') REPLY='裺' ;;
    '195018') REPLY='㒻' ;;
    '195019') REPLY='𧢮' ;;
    '195020') REPLY='𧥦' ;;
    '195021') REPLY='䚾' ;;
    '195022') REPLY='䛇' ;;
    '195023') REPLY='誠' ;;
    '195026') REPLY='豕' ;;
    '195027') REPLY='𧲨' ;;
    '195028') REPLY='貫' ;;
    '195029') REPLY='賁' ;;
    '195030') REPLY='贛' ;;
    '195031') REPLY='起' ;;
    '195032') REPLY='𧼯' ;;
    '195033') REPLY='𠠄' ;;
    '195034') REPLY='跋' ;;
    '195035') REPLY='趼' ;;
    '195036') REPLY='跰' ;;
    '195037') REPLY='𠣞' ;;
    '195038') REPLY='軔' ;;
    '195040') REPLY='𨗒' ;;
    '195041') REPLY='𨗭' ;;
    '195042') REPLY='邔' ;;
    '195043') REPLY='郱' ;;
    '195044') REPLY='鄑' ;;
    '195045') REPLY='𨜮' ;;
    '195046') REPLY='鄛' ;;
    '195047') REPLY='鈸' ;;
    '195048') REPLY='鋗' ;;
    '195049') REPLY='鋘' ;;
    '195050') REPLY='鉼' ;;
    '195051') REPLY='鏹' ;;
    '195052') REPLY='鐕' ;;
    '195053') REPLY='𨯺' ;;
    '195054') REPLY='開' ;;
    '195055') REPLY='䦕' ;;
    '195056') REPLY='閷' ;;
    '195057') REPLY='𨵷' ;;
    '195058') REPLY='䧦' ;;
    '195059') REPLY='雃' ;;
    '195060') REPLY='嶲' ;;
    '195061') REPLY='霣' ;;
    '195062') REPLY='𩅅' ;;
    '195063') REPLY='𩈚' ;;
    '195064') REPLY='䩮' ;;
    '195065') REPLY='䩶' ;;
    '195066') REPLY='韠' ;;
    '195067') REPLY='𩐊' ;;
    '195068') REPLY='䪲' ;;
    '195069') REPLY='𩒖' ;;
    '195072') REPLY='頩' ;;
    '195073') REPLY='𩖶' ;;
    '195074') REPLY='飢' ;;
    '195075') REPLY='䬳' ;;
    '195076') REPLY='餩' ;;
    '195077') REPLY='馧' ;;
    '195078') REPLY='駂' ;;
    '195079') REPLY='駾' ;;
    '195080') REPLY='䯎' ;;
    '195081') REPLY='𩬰' ;;
    '195083') REPLY='鱀' ;;
    '195084') REPLY='鳽' ;;
    '195085') REPLY='䳎' ;;
    '195086') REPLY='䳭' ;;
    '195087') REPLY='鵧' ;;
    '195088') REPLY='𪃎' ;;
    '195089') REPLY='䳸' ;;
    '195090') REPLY='𪄅' ;;
    '195091') REPLY='𪈎' ;;
    '195092') REPLY='𪊑' ;;
    '195093') REPLY='麻' ;;
    '195094') REPLY='䵖' ;;
    '195095') REPLY='黹' ;;
    '195096') REPLY='黾' ;;
    '195097') REPLY='鼅' ;;
    '195098') REPLY='鼏' ;;
    '195099') REPLY='鼖' ;;
    '195100') REPLY='鼻' ;;
    '195101') REPLY='𪘀' ;;
    *) return 1 ;;
  esac
}

# Code point decimal -> su minúscula (toLowerCase).
_emoji_lower_code_point() {
  case $1 in
    '65') REPLY='a' ;;
    '66') REPLY='b' ;;
    '67') REPLY='c' ;;
    '68') REPLY='d' ;;
    '69') REPLY='e' ;;
    '70') REPLY='f' ;;
    '71') REPLY='g' ;;
    '72') REPLY='h' ;;
    '73') REPLY='i' ;;
    '74') REPLY='j' ;;
    '75'|'8490') REPLY='k' ;;
    '76') REPLY='l' ;;
    '77') REPLY='m' ;;
    '78') REPLY='n' ;;
    '79') REPLY='o' ;;
    '80') REPLY='p' ;;
    '81') REPLY='q' ;;
    '82') REPLY='r' ;;
    '83') REPLY='s' ;;
    '84') REPLY='t' ;;
    '85') REPLY='u' ;;
    '86') REPLY='v' ;;
    '87') REPLY='w' ;;
    '88') REPLY='x' ;;
    '89') REPLY='y' ;;
    '90') REPLY='z' ;;
    '192') REPLY='à' ;;
    '193') REPLY='á' ;;
    '194') REPLY='â' ;;
    '195') REPLY='ã' ;;
    '196') REPLY='ä' ;;
    '197'|'8491') REPLY='å' ;;
    '198') REPLY='æ' ;;
    '199') REPLY='ç' ;;
    '200') REPLY='è' ;;
    '201') REPLY='é' ;;
    '202') REPLY='ê' ;;
    '203') REPLY='ë' ;;
    '204') REPLY='ì' ;;
    '205') REPLY='í' ;;
    '206') REPLY='î' ;;
    '207') REPLY='ï' ;;
    '208') REPLY='ð' ;;
    '209') REPLY='ñ' ;;
    '210') REPLY='ò' ;;
    '211') REPLY='ó' ;;
    '212') REPLY='ô' ;;
    '213') REPLY='õ' ;;
    '214') REPLY='ö' ;;
    '216') REPLY='ø' ;;
    '217') REPLY='ù' ;;
    '218') REPLY='ú' ;;
    '219') REPLY='û' ;;
    '220') REPLY='ü' ;;
    '221') REPLY='ý' ;;
    '222') REPLY='þ' ;;
    '256') REPLY='ā' ;;
    '258') REPLY='ă' ;;
    '260') REPLY='ą' ;;
    '262') REPLY='ć' ;;
    '264') REPLY='ĉ' ;;
    '266') REPLY='ċ' ;;
    '268') REPLY='č' ;;
    '270') REPLY='ď' ;;
    '272') REPLY='đ' ;;
    '274') REPLY='ē' ;;
    '276') REPLY='ĕ' ;;
    '278') REPLY='ė' ;;
    '280') REPLY='ę' ;;
    '282') REPLY='ě' ;;
    '284') REPLY='ĝ' ;;
    '286') REPLY='ğ' ;;
    '288') REPLY='ġ' ;;
    '290') REPLY='ģ' ;;
    '292') REPLY='ĥ' ;;
    '294') REPLY='ħ' ;;
    '296') REPLY='ĩ' ;;
    '298') REPLY='ī' ;;
    '300') REPLY='ĭ' ;;
    '302') REPLY='į' ;;
    '304') REPLY='i̇' ;;
    '306') REPLY='ĳ' ;;
    '308') REPLY='ĵ' ;;
    '310') REPLY='ķ' ;;
    '313') REPLY='ĺ' ;;
    '315') REPLY='ļ' ;;
    '317') REPLY='ľ' ;;
    '319') REPLY='ŀ' ;;
    '321') REPLY='ł' ;;
    '323') REPLY='ń' ;;
    '325') REPLY='ņ' ;;
    '327') REPLY='ň' ;;
    '330') REPLY='ŋ' ;;
    '332') REPLY='ō' ;;
    '334') REPLY='ŏ' ;;
    '336') REPLY='ő' ;;
    '338') REPLY='œ' ;;
    '340') REPLY='ŕ' ;;
    '342') REPLY='ŗ' ;;
    '344') REPLY='ř' ;;
    '346') REPLY='ś' ;;
    '348') REPLY='ŝ' ;;
    '350') REPLY='ş' ;;
    '352') REPLY='š' ;;
    '354') REPLY='ţ' ;;
    '356') REPLY='ť' ;;
    '358') REPLY='ŧ' ;;
    '360') REPLY='ũ' ;;
    '362') REPLY='ū' ;;
    '364') REPLY='ŭ' ;;
    '366') REPLY='ů' ;;
    '368') REPLY='ű' ;;
    '370') REPLY='ų' ;;
    '372') REPLY='ŵ' ;;
    '374') REPLY='ŷ' ;;
    '376') REPLY='ÿ' ;;
    '377') REPLY='ź' ;;
    '379') REPLY='ż' ;;
    '381') REPLY='ž' ;;
    '385') REPLY='ɓ' ;;
    '386') REPLY='ƃ' ;;
    '388') REPLY='ƅ' ;;
    '390') REPLY='ɔ' ;;
    '391') REPLY='ƈ' ;;
    '393') REPLY='ɖ' ;;
    '394') REPLY='ɗ' ;;
    '395') REPLY='ƌ' ;;
    '398') REPLY='ǝ' ;;
    '399') REPLY='ə' ;;
    '400') REPLY='ɛ' ;;
    '401') REPLY='ƒ' ;;
    '403') REPLY='ɠ' ;;
    '404') REPLY='ɣ' ;;
    '406') REPLY='ɩ' ;;
    '407') REPLY='ɨ' ;;
    '408') REPLY='ƙ' ;;
    '412') REPLY='ɯ' ;;
    '413') REPLY='ɲ' ;;
    '415') REPLY='ɵ' ;;
    '416') REPLY='ơ' ;;
    '418') REPLY='ƣ' ;;
    '420') REPLY='ƥ' ;;
    '422') REPLY='ʀ' ;;
    '423') REPLY='ƨ' ;;
    '425') REPLY='ʃ' ;;
    '428') REPLY='ƭ' ;;
    '430') REPLY='ʈ' ;;
    '431') REPLY='ư' ;;
    '433') REPLY='ʊ' ;;
    '434') REPLY='ʋ' ;;
    '435') REPLY='ƴ' ;;
    '437') REPLY='ƶ' ;;
    '439') REPLY='ʒ' ;;
    '440') REPLY='ƹ' ;;
    '444') REPLY='ƽ' ;;
    '452'|'453') REPLY='ǆ' ;;
    '455'|'456') REPLY='ǉ' ;;
    '458'|'459') REPLY='ǌ' ;;
    '461') REPLY='ǎ' ;;
    '463') REPLY='ǐ' ;;
    '465') REPLY='ǒ' ;;
    '467') REPLY='ǔ' ;;
    '469') REPLY='ǖ' ;;
    '471') REPLY='ǘ' ;;
    '473') REPLY='ǚ' ;;
    '475') REPLY='ǜ' ;;
    '478') REPLY='ǟ' ;;
    '480') REPLY='ǡ' ;;
    '482') REPLY='ǣ' ;;
    '484') REPLY='ǥ' ;;
    '486') REPLY='ǧ' ;;
    '488') REPLY='ǩ' ;;
    '490') REPLY='ǫ' ;;
    '492') REPLY='ǭ' ;;
    '494') REPLY='ǯ' ;;
    '497'|'498') REPLY='ǳ' ;;
    '500') REPLY='ǵ' ;;
    '502') REPLY='ƕ' ;;
    '503') REPLY='ƿ' ;;
    '504') REPLY='ǹ' ;;
    '506') REPLY='ǻ' ;;
    '508') REPLY='ǽ' ;;
    '510') REPLY='ǿ' ;;
    '512') REPLY='ȁ' ;;
    '514') REPLY='ȃ' ;;
    '516') REPLY='ȅ' ;;
    '518') REPLY='ȇ' ;;
    '520') REPLY='ȉ' ;;
    '522') REPLY='ȋ' ;;
    '524') REPLY='ȍ' ;;
    '526') REPLY='ȏ' ;;
    '528') REPLY='ȑ' ;;
    '530') REPLY='ȓ' ;;
    '532') REPLY='ȕ' ;;
    '534') REPLY='ȗ' ;;
    '536') REPLY='ș' ;;
    '538') REPLY='ț' ;;
    '540') REPLY='ȝ' ;;
    '542') REPLY='ȟ' ;;
    '544') REPLY='ƞ' ;;
    '546') REPLY='ȣ' ;;
    '548') REPLY='ȥ' ;;
    '550') REPLY='ȧ' ;;
    '552') REPLY='ȩ' ;;
    '554') REPLY='ȫ' ;;
    '556') REPLY='ȭ' ;;
    '558') REPLY='ȯ' ;;
    '560') REPLY='ȱ' ;;
    '562') REPLY='ȳ' ;;
    '570') REPLY='ⱥ' ;;
    '571') REPLY='ȼ' ;;
    '573') REPLY='ƚ' ;;
    '574') REPLY='ⱦ' ;;
    '577') REPLY='ɂ' ;;
    '579') REPLY='ƀ' ;;
    '580') REPLY='ʉ' ;;
    '581') REPLY='ʌ' ;;
    '582') REPLY='ɇ' ;;
    '584') REPLY='ɉ' ;;
    '586') REPLY='ɋ' ;;
    '588') REPLY='ɍ' ;;
    '590') REPLY='ɏ' ;;
    '880') REPLY='ͱ' ;;
    '882') REPLY='ͳ' ;;
    '886') REPLY='ͷ' ;;
    '895') REPLY='ϳ' ;;
    '902') REPLY='ά' ;;
    '904') REPLY='έ' ;;
    '905') REPLY='ή' ;;
    '906') REPLY='ί' ;;
    '908') REPLY='ό' ;;
    '910') REPLY='ύ' ;;
    '911') REPLY='ώ' ;;
    '913') REPLY='α' ;;
    '914') REPLY='β' ;;
    '915') REPLY='γ' ;;
    '916') REPLY='δ' ;;
    '917') REPLY='ε' ;;
    '918') REPLY='ζ' ;;
    '919') REPLY='η' ;;
    '920'|'1012') REPLY='θ' ;;
    '921') REPLY='ι' ;;
    '922') REPLY='κ' ;;
    '923') REPLY='λ' ;;
    '924') REPLY='μ' ;;
    '925') REPLY='ν' ;;
    '926') REPLY='ξ' ;;
    '927') REPLY='ο' ;;
    '928') REPLY='π' ;;
    '929') REPLY='ρ' ;;
    '931') REPLY='σ' ;;
    '932') REPLY='τ' ;;
    '933') REPLY='υ' ;;
    '934') REPLY='φ' ;;
    '935') REPLY='χ' ;;
    '936') REPLY='ψ' ;;
    '937'|'8486') REPLY='ω' ;;
    '938') REPLY='ϊ' ;;
    '939') REPLY='ϋ' ;;
    '975') REPLY='ϗ' ;;
    '984') REPLY='ϙ' ;;
    '986') REPLY='ϛ' ;;
    '988') REPLY='ϝ' ;;
    '990') REPLY='ϟ' ;;
    '992') REPLY='ϡ' ;;
    '994') REPLY='ϣ' ;;
    '996') REPLY='ϥ' ;;
    '998') REPLY='ϧ' ;;
    '1000') REPLY='ϩ' ;;
    '1002') REPLY='ϫ' ;;
    '1004') REPLY='ϭ' ;;
    '1006') REPLY='ϯ' ;;
    '1015') REPLY='ϸ' ;;
    '1017') REPLY='ϲ' ;;
    '1018') REPLY='ϻ' ;;
    '1021') REPLY='ͻ' ;;
    '1022') REPLY='ͼ' ;;
    '1023') REPLY='ͽ' ;;
    '1024') REPLY='ѐ' ;;
    '1025') REPLY='ё' ;;
    '1026') REPLY='ђ' ;;
    '1027') REPLY='ѓ' ;;
    '1028') REPLY='є' ;;
    '1029') REPLY='ѕ' ;;
    '1030') REPLY='і' ;;
    '1031') REPLY='ї' ;;
    '1032') REPLY='ј' ;;
    '1033') REPLY='љ' ;;
    '1034') REPLY='њ' ;;
    '1035') REPLY='ћ' ;;
    '1036') REPLY='ќ' ;;
    '1037') REPLY='ѝ' ;;
    '1038') REPLY='ў' ;;
    '1039') REPLY='џ' ;;
    '1040') REPLY='а' ;;
    '1041') REPLY='б' ;;
    '1042') REPLY='в' ;;
    '1043') REPLY='г' ;;
    '1044') REPLY='д' ;;
    '1045') REPLY='е' ;;
    '1046') REPLY='ж' ;;
    '1047') REPLY='з' ;;
    '1048') REPLY='и' ;;
    '1049') REPLY='й' ;;
    '1050') REPLY='к' ;;
    '1051') REPLY='л' ;;
    '1052') REPLY='м' ;;
    '1053') REPLY='н' ;;
    '1054') REPLY='о' ;;
    '1055') REPLY='п' ;;
    '1056') REPLY='р' ;;
    '1057') REPLY='с' ;;
    '1058') REPLY='т' ;;
    '1059') REPLY='у' ;;
    '1060') REPLY='ф' ;;
    '1061') REPLY='х' ;;
    '1062') REPLY='ц' ;;
    '1063') REPLY='ч' ;;
    '1064') REPLY='ш' ;;
    '1065') REPLY='щ' ;;
    '1066') REPLY='ъ' ;;
    '1067') REPLY='ы' ;;
    '1068') REPLY='ь' ;;
    '1069') REPLY='э' ;;
    '1070') REPLY='ю' ;;
    '1071') REPLY='я' ;;
    '1120') REPLY='ѡ' ;;
    '1122') REPLY='ѣ' ;;
    '1124') REPLY='ѥ' ;;
    '1126') REPLY='ѧ' ;;
    '1128') REPLY='ѩ' ;;
    '1130') REPLY='ѫ' ;;
    '1132') REPLY='ѭ' ;;
    '1134') REPLY='ѯ' ;;
    '1136') REPLY='ѱ' ;;
    '1138') REPLY='ѳ' ;;
    '1140') REPLY='ѵ' ;;
    '1142') REPLY='ѷ' ;;
    '1144') REPLY='ѹ' ;;
    '1146') REPLY='ѻ' ;;
    '1148') REPLY='ѽ' ;;
    '1150') REPLY='ѿ' ;;
    '1152') REPLY='ҁ' ;;
    '1162') REPLY='ҋ' ;;
    '1164') REPLY='ҍ' ;;
    '1166') REPLY='ҏ' ;;
    '1168') REPLY='ґ' ;;
    '1170') REPLY='ғ' ;;
    '1172') REPLY='ҕ' ;;
    '1174') REPLY='җ' ;;
    '1176') REPLY='ҙ' ;;
    '1178') REPLY='қ' ;;
    '1180') REPLY='ҝ' ;;
    '1182') REPLY='ҟ' ;;
    '1184') REPLY='ҡ' ;;
    '1186') REPLY='ң' ;;
    '1188') REPLY='ҥ' ;;
    '1190') REPLY='ҧ' ;;
    '1192') REPLY='ҩ' ;;
    '1194') REPLY='ҫ' ;;
    '1196') REPLY='ҭ' ;;
    '1198') REPLY='ү' ;;
    '1200') REPLY='ұ' ;;
    '1202') REPLY='ҳ' ;;
    '1204') REPLY='ҵ' ;;
    '1206') REPLY='ҷ' ;;
    '1208') REPLY='ҹ' ;;
    '1210') REPLY='һ' ;;
    '1212') REPLY='ҽ' ;;
    '1214') REPLY='ҿ' ;;
    '1216') REPLY='ӏ' ;;
    '1217') REPLY='ӂ' ;;
    '1219') REPLY='ӄ' ;;
    '1221') REPLY='ӆ' ;;
    '1223') REPLY='ӈ' ;;
    '1225') REPLY='ӊ' ;;
    '1227') REPLY='ӌ' ;;
    '1229') REPLY='ӎ' ;;
    '1232') REPLY='ӑ' ;;
    '1234') REPLY='ӓ' ;;
    '1236') REPLY='ӕ' ;;
    '1238') REPLY='ӗ' ;;
    '1240') REPLY='ә' ;;
    '1242') REPLY='ӛ' ;;
    '1244') REPLY='ӝ' ;;
    '1246') REPLY='ӟ' ;;
    '1248') REPLY='ӡ' ;;
    '1250') REPLY='ӣ' ;;
    '1252') REPLY='ӥ' ;;
    '1254') REPLY='ӧ' ;;
    '1256') REPLY='ө' ;;
    '1258') REPLY='ӫ' ;;
    '1260') REPLY='ӭ' ;;
    '1262') REPLY='ӯ' ;;
    '1264') REPLY='ӱ' ;;
    '1266') REPLY='ӳ' ;;
    '1268') REPLY='ӵ' ;;
    '1270') REPLY='ӷ' ;;
    '1272') REPLY='ӹ' ;;
    '1274') REPLY='ӻ' ;;
    '1276') REPLY='ӽ' ;;
    '1278') REPLY='ӿ' ;;
    '1280') REPLY='ԁ' ;;
    '1282') REPLY='ԃ' ;;
    '1284') REPLY='ԅ' ;;
    '1286') REPLY='ԇ' ;;
    '1288') REPLY='ԉ' ;;
    '1290') REPLY='ԋ' ;;
    '1292') REPLY='ԍ' ;;
    '1294') REPLY='ԏ' ;;
    '1296') REPLY='ԑ' ;;
    '1298') REPLY='ԓ' ;;
    '1300') REPLY='ԕ' ;;
    '1302') REPLY='ԗ' ;;
    '1304') REPLY='ԙ' ;;
    '1306') REPLY='ԛ' ;;
    '1308') REPLY='ԝ' ;;
    '1310') REPLY='ԟ' ;;
    '1312') REPLY='ԡ' ;;
    '1314') REPLY='ԣ' ;;
    '1316') REPLY='ԥ' ;;
    '1318') REPLY='ԧ' ;;
    '1320') REPLY='ԩ' ;;
    '1322') REPLY='ԫ' ;;
    '1324') REPLY='ԭ' ;;
    '1326') REPLY='ԯ' ;;
    '1329') REPLY='ա' ;;
    '1330') REPLY='բ' ;;
    '1331') REPLY='գ' ;;
    '1332') REPLY='դ' ;;
    '1333') REPLY='ե' ;;
    '1334') REPLY='զ' ;;
    '1335') REPLY='է' ;;
    '1336') REPLY='ը' ;;
    '1337') REPLY='թ' ;;
    '1338') REPLY='ժ' ;;
    '1339') REPLY='ի' ;;
    '1340') REPLY='լ' ;;
    '1341') REPLY='խ' ;;
    '1342') REPLY='ծ' ;;
    '1343') REPLY='կ' ;;
    '1344') REPLY='հ' ;;
    '1345') REPLY='ձ' ;;
    '1346') REPLY='ղ' ;;
    '1347') REPLY='ճ' ;;
    '1348') REPLY='մ' ;;
    '1349') REPLY='յ' ;;
    '1350') REPLY='ն' ;;
    '1351') REPLY='շ' ;;
    '1352') REPLY='ո' ;;
    '1353') REPLY='չ' ;;
    '1354') REPLY='պ' ;;
    '1355') REPLY='ջ' ;;
    '1356') REPLY='ռ' ;;
    '1357') REPLY='ս' ;;
    '1358') REPLY='վ' ;;
    '1359') REPLY='տ' ;;
    '1360') REPLY='ր' ;;
    '1361') REPLY='ց' ;;
    '1362') REPLY='ւ' ;;
    '1363') REPLY='փ' ;;
    '1364') REPLY='ք' ;;
    '1365') REPLY='օ' ;;
    '1366') REPLY='ֆ' ;;
    '4256') REPLY='ⴀ' ;;
    '4257') REPLY='ⴁ' ;;
    '4258') REPLY='ⴂ' ;;
    '4259') REPLY='ⴃ' ;;
    '4260') REPLY='ⴄ' ;;
    '4261') REPLY='ⴅ' ;;
    '4262') REPLY='ⴆ' ;;
    '4263') REPLY='ⴇ' ;;
    '4264') REPLY='ⴈ' ;;
    '4265') REPLY='ⴉ' ;;
    '4266') REPLY='ⴊ' ;;
    '4267') REPLY='ⴋ' ;;
    '4268') REPLY='ⴌ' ;;
    '4269') REPLY='ⴍ' ;;
    '4270') REPLY='ⴎ' ;;
    '4271') REPLY='ⴏ' ;;
    '4272') REPLY='ⴐ' ;;
    '4273') REPLY='ⴑ' ;;
    '4274') REPLY='ⴒ' ;;
    '4275') REPLY='ⴓ' ;;
    '4276') REPLY='ⴔ' ;;
    '4277') REPLY='ⴕ' ;;
    '4278') REPLY='ⴖ' ;;
    '4279') REPLY='ⴗ' ;;
    '4280') REPLY='ⴘ' ;;
    '4281') REPLY='ⴙ' ;;
    '4282') REPLY='ⴚ' ;;
    '4283') REPLY='ⴛ' ;;
    '4284') REPLY='ⴜ' ;;
    '4285') REPLY='ⴝ' ;;
    '4286') REPLY='ⴞ' ;;
    '4287') REPLY='ⴟ' ;;
    '4288') REPLY='ⴠ' ;;
    '4289') REPLY='ⴡ' ;;
    '4290') REPLY='ⴢ' ;;
    '4291') REPLY='ⴣ' ;;
    '4292') REPLY='ⴤ' ;;
    '4293') REPLY='ⴥ' ;;
    '4295') REPLY='ⴧ' ;;
    '4301') REPLY='ⴭ' ;;
    '5024') REPLY='ꭰ' ;;
    '5025') REPLY='ꭱ' ;;
    '5026') REPLY='ꭲ' ;;
    '5027') REPLY='ꭳ' ;;
    '5028') REPLY='ꭴ' ;;
    '5029') REPLY='ꭵ' ;;
    '5030') REPLY='ꭶ' ;;
    '5031') REPLY='ꭷ' ;;
    '5032') REPLY='ꭸ' ;;
    '5033') REPLY='ꭹ' ;;
    '5034') REPLY='ꭺ' ;;
    '5035') REPLY='ꭻ' ;;
    '5036') REPLY='ꭼ' ;;
    '5037') REPLY='ꭽ' ;;
    '5038') REPLY='ꭾ' ;;
    '5039') REPLY='ꭿ' ;;
    '5040') REPLY='ꮀ' ;;
    '5041') REPLY='ꮁ' ;;
    '5042') REPLY='ꮂ' ;;
    '5043') REPLY='ꮃ' ;;
    '5044') REPLY='ꮄ' ;;
    '5045') REPLY='ꮅ' ;;
    '5046') REPLY='ꮆ' ;;
    '5047') REPLY='ꮇ' ;;
    '5048') REPLY='ꮈ' ;;
    '5049') REPLY='ꮉ' ;;
    '5050') REPLY='ꮊ' ;;
    '5051') REPLY='ꮋ' ;;
    '5052') REPLY='ꮌ' ;;
    '5053') REPLY='ꮍ' ;;
    '5054') REPLY='ꮎ' ;;
    '5055') REPLY='ꮏ' ;;
    '5056') REPLY='ꮐ' ;;
    '5057') REPLY='ꮑ' ;;
    '5058') REPLY='ꮒ' ;;
    '5059') REPLY='ꮓ' ;;
    '5060') REPLY='ꮔ' ;;
    '5061') REPLY='ꮕ' ;;
    '5062') REPLY='ꮖ' ;;
    '5063') REPLY='ꮗ' ;;
    '5064') REPLY='ꮘ' ;;
    '5065') REPLY='ꮙ' ;;
    '5066') REPLY='ꮚ' ;;
    '5067') REPLY='ꮛ' ;;
    '5068') REPLY='ꮜ' ;;
    '5069') REPLY='ꮝ' ;;
    '5070') REPLY='ꮞ' ;;
    '5071') REPLY='ꮟ' ;;
    '5072') REPLY='ꮠ' ;;
    '5073') REPLY='ꮡ' ;;
    '5074') REPLY='ꮢ' ;;
    '5075') REPLY='ꮣ' ;;
    '5076') REPLY='ꮤ' ;;
    '5077') REPLY='ꮥ' ;;
    '5078') REPLY='ꮦ' ;;
    '5079') REPLY='ꮧ' ;;
    '5080') REPLY='ꮨ' ;;
    '5081') REPLY='ꮩ' ;;
    '5082') REPLY='ꮪ' ;;
    '5083') REPLY='ꮫ' ;;
    '5084') REPLY='ꮬ' ;;
    '5085') REPLY='ꮭ' ;;
    '5086') REPLY='ꮮ' ;;
    '5087') REPLY='ꮯ' ;;
    '5088') REPLY='ꮰ' ;;
    '5089') REPLY='ꮱ' ;;
    '5090') REPLY='ꮲ' ;;
    '5091') REPLY='ꮳ' ;;
    '5092') REPLY='ꮴ' ;;
    '5093') REPLY='ꮵ' ;;
    '5094') REPLY='ꮶ' ;;
    '5095') REPLY='ꮷ' ;;
    '5096') REPLY='ꮸ' ;;
    '5097') REPLY='ꮹ' ;;
    '5098') REPLY='ꮺ' ;;
    '5099') REPLY='ꮻ' ;;
    '5100') REPLY='ꮼ' ;;
    '5101') REPLY='ꮽ' ;;
    '5102') REPLY='ꮾ' ;;
    '5103') REPLY='ꮿ' ;;
    '5104') REPLY='ᏸ' ;;
    '5105') REPLY='ᏹ' ;;
    '5106') REPLY='ᏺ' ;;
    '5107') REPLY='ᏻ' ;;
    '5108') REPLY='ᏼ' ;;
    '5109') REPLY='ᏽ' ;;
    '7305') REPLY='ᲊ' ;;
    '7312') REPLY='ა' ;;
    '7313') REPLY='ბ' ;;
    '7314') REPLY='გ' ;;
    '7315') REPLY='დ' ;;
    '7316') REPLY='ე' ;;
    '7317') REPLY='ვ' ;;
    '7318') REPLY='ზ' ;;
    '7319') REPLY='თ' ;;
    '7320') REPLY='ი' ;;
    '7321') REPLY='კ' ;;
    '7322') REPLY='ლ' ;;
    '7323') REPLY='მ' ;;
    '7324') REPLY='ნ' ;;
    '7325') REPLY='ო' ;;
    '7326') REPLY='პ' ;;
    '7327') REPLY='ჟ' ;;
    '7328') REPLY='რ' ;;
    '7329') REPLY='ს' ;;
    '7330') REPLY='ტ' ;;
    '7331') REPLY='უ' ;;
    '7332') REPLY='ფ' ;;
    '7333') REPLY='ქ' ;;
    '7334') REPLY='ღ' ;;
    '7335') REPLY='ყ' ;;
    '7336') REPLY='შ' ;;
    '7337') REPLY='ჩ' ;;
    '7338') REPLY='ც' ;;
    '7339') REPLY='ძ' ;;
    '7340') REPLY='წ' ;;
    '7341') REPLY='ჭ' ;;
    '7342') REPLY='ხ' ;;
    '7343') REPLY='ჯ' ;;
    '7344') REPLY='ჰ' ;;
    '7345') REPLY='ჱ' ;;
    '7346') REPLY='ჲ' ;;
    '7347') REPLY='ჳ' ;;
    '7348') REPLY='ჴ' ;;
    '7349') REPLY='ჵ' ;;
    '7350') REPLY='ჶ' ;;
    '7351') REPLY='ჷ' ;;
    '7352') REPLY='ჸ' ;;
    '7353') REPLY='ჹ' ;;
    '7354') REPLY='ჺ' ;;
    '7357') REPLY='ჽ' ;;
    '7358') REPLY='ჾ' ;;
    '7359') REPLY='ჿ' ;;
    '7680') REPLY='ḁ' ;;
    '7682') REPLY='ḃ' ;;
    '7684') REPLY='ḅ' ;;
    '7686') REPLY='ḇ' ;;
    '7688') REPLY='ḉ' ;;
    '7690') REPLY='ḋ' ;;
    '7692') REPLY='ḍ' ;;
    '7694') REPLY='ḏ' ;;
    '7696') REPLY='ḑ' ;;
    '7698') REPLY='ḓ' ;;
    '7700') REPLY='ḕ' ;;
    '7702') REPLY='ḗ' ;;
    '7704') REPLY='ḙ' ;;
    '7706') REPLY='ḛ' ;;
    '7708') REPLY='ḝ' ;;
    '7710') REPLY='ḟ' ;;
    '7712') REPLY='ḡ' ;;
    '7714') REPLY='ḣ' ;;
    '7716') REPLY='ḥ' ;;
    '7718') REPLY='ḧ' ;;
    '7720') REPLY='ḩ' ;;
    '7722') REPLY='ḫ' ;;
    '7724') REPLY='ḭ' ;;
    '7726') REPLY='ḯ' ;;
    '7728') REPLY='ḱ' ;;
    '7730') REPLY='ḳ' ;;
    '7732') REPLY='ḵ' ;;
    '7734') REPLY='ḷ' ;;
    '7736') REPLY='ḹ' ;;
    '7738') REPLY='ḻ' ;;
    '7740') REPLY='ḽ' ;;
    '7742') REPLY='ḿ' ;;
    '7744') REPLY='ṁ' ;;
    '7746') REPLY='ṃ' ;;
    '7748') REPLY='ṅ' ;;
    '7750') REPLY='ṇ' ;;
    '7752') REPLY='ṉ' ;;
    '7754') REPLY='ṋ' ;;
    '7756') REPLY='ṍ' ;;
    '7758') REPLY='ṏ' ;;
    '7760') REPLY='ṑ' ;;
    '7762') REPLY='ṓ' ;;
    '7764') REPLY='ṕ' ;;
    '7766') REPLY='ṗ' ;;
    '7768') REPLY='ṙ' ;;
    '7770') REPLY='ṛ' ;;
    '7772') REPLY='ṝ' ;;
    '7774') REPLY='ṟ' ;;
    '7776') REPLY='ṡ' ;;
    '7778') REPLY='ṣ' ;;
    '7780') REPLY='ṥ' ;;
    '7782') REPLY='ṧ' ;;
    '7784') REPLY='ṩ' ;;
    '7786') REPLY='ṫ' ;;
    '7788') REPLY='ṭ' ;;
    '7790') REPLY='ṯ' ;;
    '7792') REPLY='ṱ' ;;
    '7794') REPLY='ṳ' ;;
    '7796') REPLY='ṵ' ;;
    '7798') REPLY='ṷ' ;;
    '7800') REPLY='ṹ' ;;
    '7802') REPLY='ṻ' ;;
    '7804') REPLY='ṽ' ;;
    '7806') REPLY='ṿ' ;;
    '7808') REPLY='ẁ' ;;
    '7810') REPLY='ẃ' ;;
    '7812') REPLY='ẅ' ;;
    '7814') REPLY='ẇ' ;;
    '7816') REPLY='ẉ' ;;
    '7818') REPLY='ẋ' ;;
    '7820') REPLY='ẍ' ;;
    '7822') REPLY='ẏ' ;;
    '7824') REPLY='ẑ' ;;
    '7826') REPLY='ẓ' ;;
    '7828') REPLY='ẕ' ;;
    '7838') REPLY='ß' ;;
    '7840') REPLY='ạ' ;;
    '7842') REPLY='ả' ;;
    '7844') REPLY='ấ' ;;
    '7846') REPLY='ầ' ;;
    '7848') REPLY='ẩ' ;;
    '7850') REPLY='ẫ' ;;
    '7852') REPLY='ậ' ;;
    '7854') REPLY='ắ' ;;
    '7856') REPLY='ằ' ;;
    '7858') REPLY='ẳ' ;;
    '7860') REPLY='ẵ' ;;
    '7862') REPLY='ặ' ;;
    '7864') REPLY='ẹ' ;;
    '7866') REPLY='ẻ' ;;
    '7868') REPLY='ẽ' ;;
    '7870') REPLY='ế' ;;
    '7872') REPLY='ề' ;;
    '7874') REPLY='ể' ;;
    '7876') REPLY='ễ' ;;
    '7878') REPLY='ệ' ;;
    '7880') REPLY='ỉ' ;;
    '7882') REPLY='ị' ;;
    '7884') REPLY='ọ' ;;
    '7886') REPLY='ỏ' ;;
    '7888') REPLY='ố' ;;
    '7890') REPLY='ồ' ;;
    '7892') REPLY='ổ' ;;
    '7894') REPLY='ỗ' ;;
    '7896') REPLY='ộ' ;;
    '7898') REPLY='ớ' ;;
    '7900') REPLY='ờ' ;;
    '7902') REPLY='ở' ;;
    '7904') REPLY='ỡ' ;;
    '7906') REPLY='ợ' ;;
    '7908') REPLY='ụ' ;;
    '7910') REPLY='ủ' ;;
    '7912') REPLY='ứ' ;;
    '7914') REPLY='ừ' ;;
    '7916') REPLY='ử' ;;
    '7918') REPLY='ữ' ;;
    '7920') REPLY='ự' ;;
    '7922') REPLY='ỳ' ;;
    '7924') REPLY='ỵ' ;;
    '7926') REPLY='ỷ' ;;
    '7928') REPLY='ỹ' ;;
    '7930') REPLY='ỻ' ;;
    '7932') REPLY='ỽ' ;;
    '7934') REPLY='ỿ' ;;
    '7944') REPLY='ἀ' ;;
    '7945') REPLY='ἁ' ;;
    '7946') REPLY='ἂ' ;;
    '7947') REPLY='ἃ' ;;
    '7948') REPLY='ἄ' ;;
    '7949') REPLY='ἅ' ;;
    '7950') REPLY='ἆ' ;;
    '7951') REPLY='ἇ' ;;
    '7960') REPLY='ἐ' ;;
    '7961') REPLY='ἑ' ;;
    '7962') REPLY='ἒ' ;;
    '7963') REPLY='ἓ' ;;
    '7964') REPLY='ἔ' ;;
    '7965') REPLY='ἕ' ;;
    '7976') REPLY='ἠ' ;;
    '7977') REPLY='ἡ' ;;
    '7978') REPLY='ἢ' ;;
    '7979') REPLY='ἣ' ;;
    '7980') REPLY='ἤ' ;;
    '7981') REPLY='ἥ' ;;
    '7982') REPLY='ἦ' ;;
    '7983') REPLY='ἧ' ;;
    '7992') REPLY='ἰ' ;;
    '7993') REPLY='ἱ' ;;
    '7994') REPLY='ἲ' ;;
    '7995') REPLY='ἳ' ;;
    '7996') REPLY='ἴ' ;;
    '7997') REPLY='ἵ' ;;
    '7998') REPLY='ἶ' ;;
    '7999') REPLY='ἷ' ;;
    '8008') REPLY='ὀ' ;;
    '8009') REPLY='ὁ' ;;
    '8010') REPLY='ὂ' ;;
    '8011') REPLY='ὃ' ;;
    '8012') REPLY='ὄ' ;;
    '8013') REPLY='ὅ' ;;
    '8025') REPLY='ὑ' ;;
    '8027') REPLY='ὓ' ;;
    '8029') REPLY='ὕ' ;;
    '8031') REPLY='ὗ' ;;
    '8040') REPLY='ὠ' ;;
    '8041') REPLY='ὡ' ;;
    '8042') REPLY='ὢ' ;;
    '8043') REPLY='ὣ' ;;
    '8044') REPLY='ὤ' ;;
    '8045') REPLY='ὥ' ;;
    '8046') REPLY='ὦ' ;;
    '8047') REPLY='ὧ' ;;
    '8072') REPLY='ᾀ' ;;
    '8073') REPLY='ᾁ' ;;
    '8074') REPLY='ᾂ' ;;
    '8075') REPLY='ᾃ' ;;
    '8076') REPLY='ᾄ' ;;
    '8077') REPLY='ᾅ' ;;
    '8078') REPLY='ᾆ' ;;
    '8079') REPLY='ᾇ' ;;
    '8088') REPLY='ᾐ' ;;
    '8089') REPLY='ᾑ' ;;
    '8090') REPLY='ᾒ' ;;
    '8091') REPLY='ᾓ' ;;
    '8092') REPLY='ᾔ' ;;
    '8093') REPLY='ᾕ' ;;
    '8094') REPLY='ᾖ' ;;
    '8095') REPLY='ᾗ' ;;
    '8104') REPLY='ᾠ' ;;
    '8105') REPLY='ᾡ' ;;
    '8106') REPLY='ᾢ' ;;
    '8107') REPLY='ᾣ' ;;
    '8108') REPLY='ᾤ' ;;
    '8109') REPLY='ᾥ' ;;
    '8110') REPLY='ᾦ' ;;
    '8111') REPLY='ᾧ' ;;
    '8120') REPLY='ᾰ' ;;
    '8121') REPLY='ᾱ' ;;
    '8122') REPLY='ὰ' ;;
    '8123') REPLY='ά' ;;
    '8124') REPLY='ᾳ' ;;
    '8136') REPLY='ὲ' ;;
    '8137') REPLY='έ' ;;
    '8138') REPLY='ὴ' ;;
    '8139') REPLY='ή' ;;
    '8140') REPLY='ῃ' ;;
    '8152') REPLY='ῐ' ;;
    '8153') REPLY='ῑ' ;;
    '8154') REPLY='ὶ' ;;
    '8155') REPLY='ί' ;;
    '8168') REPLY='ῠ' ;;
    '8169') REPLY='ῡ' ;;
    '8170') REPLY='ὺ' ;;
    '8171') REPLY='ύ' ;;
    '8172') REPLY='ῥ' ;;
    '8184') REPLY='ὸ' ;;
    '8185') REPLY='ό' ;;
    '8186') REPLY='ὼ' ;;
    '8187') REPLY='ώ' ;;
    '8188') REPLY='ῳ' ;;
    '8498') REPLY='ⅎ' ;;
    '8544') REPLY='ⅰ' ;;
    '8545') REPLY='ⅱ' ;;
    '8546') REPLY='ⅲ' ;;
    '8547') REPLY='ⅳ' ;;
    '8548') REPLY='ⅴ' ;;
    '8549') REPLY='ⅵ' ;;
    '8550') REPLY='ⅶ' ;;
    '8551') REPLY='ⅷ' ;;
    '8552') REPLY='ⅸ' ;;
    '8553') REPLY='ⅹ' ;;
    '8554') REPLY='ⅺ' ;;
    '8555') REPLY='ⅻ' ;;
    '8556') REPLY='ⅼ' ;;
    '8557') REPLY='ⅽ' ;;
    '8558') REPLY='ⅾ' ;;
    '8559') REPLY='ⅿ' ;;
    '8579') REPLY='ↄ' ;;
    '9398') REPLY='ⓐ' ;;
    '9399') REPLY='ⓑ' ;;
    '9400') REPLY='ⓒ' ;;
    '9401') REPLY='ⓓ' ;;
    '9402') REPLY='ⓔ' ;;
    '9403') REPLY='ⓕ' ;;
    '9404') REPLY='ⓖ' ;;
    '9405') REPLY='ⓗ' ;;
    '9406') REPLY='ⓘ' ;;
    '9407') REPLY='ⓙ' ;;
    '9408') REPLY='ⓚ' ;;
    '9409') REPLY='ⓛ' ;;
    '9410') REPLY='ⓜ' ;;
    '9411') REPLY='ⓝ' ;;
    '9412') REPLY='ⓞ' ;;
    '9413') REPLY='ⓟ' ;;
    '9414') REPLY='ⓠ' ;;
    '9415') REPLY='ⓡ' ;;
    '9416') REPLY='ⓢ' ;;
    '9417') REPLY='ⓣ' ;;
    '9418') REPLY='ⓤ' ;;
    '9419') REPLY='ⓥ' ;;
    '9420') REPLY='ⓦ' ;;
    '9421') REPLY='ⓧ' ;;
    '9422') REPLY='ⓨ' ;;
    '9423') REPLY='ⓩ' ;;
    '11264') REPLY='ⰰ' ;;
    '11265') REPLY='ⰱ' ;;
    '11266') REPLY='ⰲ' ;;
    '11267') REPLY='ⰳ' ;;
    '11268') REPLY='ⰴ' ;;
    '11269') REPLY='ⰵ' ;;
    '11270') REPLY='ⰶ' ;;
    '11271') REPLY='ⰷ' ;;
    '11272') REPLY='ⰸ' ;;
    '11273') REPLY='ⰹ' ;;
    '11274') REPLY='ⰺ' ;;
    '11275') REPLY='ⰻ' ;;
    '11276') REPLY='ⰼ' ;;
    '11277') REPLY='ⰽ' ;;
    '11278') REPLY='ⰾ' ;;
    '11279') REPLY='ⰿ' ;;
    '11280') REPLY='ⱀ' ;;
    '11281') REPLY='ⱁ' ;;
    '11282') REPLY='ⱂ' ;;
    '11283') REPLY='ⱃ' ;;
    '11284') REPLY='ⱄ' ;;
    '11285') REPLY='ⱅ' ;;
    '11286') REPLY='ⱆ' ;;
    '11287') REPLY='ⱇ' ;;
    '11288') REPLY='ⱈ' ;;
    '11289') REPLY='ⱉ' ;;
    '11290') REPLY='ⱊ' ;;
    '11291') REPLY='ⱋ' ;;
    '11292') REPLY='ⱌ' ;;
    '11293') REPLY='ⱍ' ;;
    '11294') REPLY='ⱎ' ;;
    '11295') REPLY='ⱏ' ;;
    '11296') REPLY='ⱐ' ;;
    '11297') REPLY='ⱑ' ;;
    '11298') REPLY='ⱒ' ;;
    '11299') REPLY='ⱓ' ;;
    '11300') REPLY='ⱔ' ;;
    '11301') REPLY='ⱕ' ;;
    '11302') REPLY='ⱖ' ;;
    '11303') REPLY='ⱗ' ;;
    '11304') REPLY='ⱘ' ;;
    '11305') REPLY='ⱙ' ;;
    '11306') REPLY='ⱚ' ;;
    '11307') REPLY='ⱛ' ;;
    '11308') REPLY='ⱜ' ;;
    '11309') REPLY='ⱝ' ;;
    '11310') REPLY='ⱞ' ;;
    '11311') REPLY='ⱟ' ;;
    '11360') REPLY='ⱡ' ;;
    '11362') REPLY='ɫ' ;;
    '11363') REPLY='ᵽ' ;;
    '11364') REPLY='ɽ' ;;
    '11367') REPLY='ⱨ' ;;
    '11369') REPLY='ⱪ' ;;
    '11371') REPLY='ⱬ' ;;
    '11373') REPLY='ɑ' ;;
    '11374') REPLY='ɱ' ;;
    '11375') REPLY='ɐ' ;;
    '11376') REPLY='ɒ' ;;
    '11378') REPLY='ⱳ' ;;
    '11381') REPLY='ⱶ' ;;
    '11390') REPLY='ȿ' ;;
    '11391') REPLY='ɀ' ;;
    '11392') REPLY='ⲁ' ;;
    '11394') REPLY='ⲃ' ;;
    '11396') REPLY='ⲅ' ;;
    '11398') REPLY='ⲇ' ;;
    '11400') REPLY='ⲉ' ;;
    '11402') REPLY='ⲋ' ;;
    '11404') REPLY='ⲍ' ;;
    '11406') REPLY='ⲏ' ;;
    '11408') REPLY='ⲑ' ;;
    '11410') REPLY='ⲓ' ;;
    '11412') REPLY='ⲕ' ;;
    '11414') REPLY='ⲗ' ;;
    '11416') REPLY='ⲙ' ;;
    '11418') REPLY='ⲛ' ;;
    '11420') REPLY='ⲝ' ;;
    '11422') REPLY='ⲟ' ;;
    '11424') REPLY='ⲡ' ;;
    '11426') REPLY='ⲣ' ;;
    '11428') REPLY='ⲥ' ;;
    '11430') REPLY='ⲧ' ;;
    '11432') REPLY='ⲩ' ;;
    '11434') REPLY='ⲫ' ;;
    '11436') REPLY='ⲭ' ;;
    '11438') REPLY='ⲯ' ;;
    '11440') REPLY='ⲱ' ;;
    '11442') REPLY='ⲳ' ;;
    '11444') REPLY='ⲵ' ;;
    '11446') REPLY='ⲷ' ;;
    '11448') REPLY='ⲹ' ;;
    '11450') REPLY='ⲻ' ;;
    '11452') REPLY='ⲽ' ;;
    '11454') REPLY='ⲿ' ;;
    '11456') REPLY='ⳁ' ;;
    '11458') REPLY='ⳃ' ;;
    '11460') REPLY='ⳅ' ;;
    '11462') REPLY='ⳇ' ;;
    '11464') REPLY='ⳉ' ;;
    '11466') REPLY='ⳋ' ;;
    '11468') REPLY='ⳍ' ;;
    '11470') REPLY='ⳏ' ;;
    '11472') REPLY='ⳑ' ;;
    '11474') REPLY='ⳓ' ;;
    '11476') REPLY='ⳕ' ;;
    '11478') REPLY='ⳗ' ;;
    '11480') REPLY='ⳙ' ;;
    '11482') REPLY='ⳛ' ;;
    '11484') REPLY='ⳝ' ;;
    '11486') REPLY='ⳟ' ;;
    '11488') REPLY='ⳡ' ;;
    '11490') REPLY='ⳣ' ;;
    '11499') REPLY='ⳬ' ;;
    '11501') REPLY='ⳮ' ;;
    '11506') REPLY='ⳳ' ;;
    '42560') REPLY='ꙁ' ;;
    '42562') REPLY='ꙃ' ;;
    '42564') REPLY='ꙅ' ;;
    '42566') REPLY='ꙇ' ;;
    '42568') REPLY='ꙉ' ;;
    '42570') REPLY='ꙋ' ;;
    '42572') REPLY='ꙍ' ;;
    '42574') REPLY='ꙏ' ;;
    '42576') REPLY='ꙑ' ;;
    '42578') REPLY='ꙓ' ;;
    '42580') REPLY='ꙕ' ;;
    '42582') REPLY='ꙗ' ;;
    '42584') REPLY='ꙙ' ;;
    '42586') REPLY='ꙛ' ;;
    '42588') REPLY='ꙝ' ;;
    '42590') REPLY='ꙟ' ;;
    '42592') REPLY='ꙡ' ;;
    '42594') REPLY='ꙣ' ;;
    '42596') REPLY='ꙥ' ;;
    '42598') REPLY='ꙧ' ;;
    '42600') REPLY='ꙩ' ;;
    '42602') REPLY='ꙫ' ;;
    '42604') REPLY='ꙭ' ;;
    '42624') REPLY='ꚁ' ;;
    '42626') REPLY='ꚃ' ;;
    '42628') REPLY='ꚅ' ;;
    '42630') REPLY='ꚇ' ;;
    '42632') REPLY='ꚉ' ;;
    '42634') REPLY='ꚋ' ;;
    '42636') REPLY='ꚍ' ;;
    '42638') REPLY='ꚏ' ;;
    '42640') REPLY='ꚑ' ;;
    '42642') REPLY='ꚓ' ;;
    '42644') REPLY='ꚕ' ;;
    '42646') REPLY='ꚗ' ;;
    '42648') REPLY='ꚙ' ;;
    '42650') REPLY='ꚛ' ;;
    '42786') REPLY='ꜣ' ;;
    '42788') REPLY='ꜥ' ;;
    '42790') REPLY='ꜧ' ;;
    '42792') REPLY='ꜩ' ;;
    '42794') REPLY='ꜫ' ;;
    '42796') REPLY='ꜭ' ;;
    '42798') REPLY='ꜯ' ;;
    '42802') REPLY='ꜳ' ;;
    '42804') REPLY='ꜵ' ;;
    '42806') REPLY='ꜷ' ;;
    '42808') REPLY='ꜹ' ;;
    '42810') REPLY='ꜻ' ;;
    '42812') REPLY='ꜽ' ;;
    '42814') REPLY='ꜿ' ;;
    '42816') REPLY='ꝁ' ;;
    '42818') REPLY='ꝃ' ;;
    '42820') REPLY='ꝅ' ;;
    '42822') REPLY='ꝇ' ;;
    '42824') REPLY='ꝉ' ;;
    '42826') REPLY='ꝋ' ;;
    '42828') REPLY='ꝍ' ;;
    '42830') REPLY='ꝏ' ;;
    '42832') REPLY='ꝑ' ;;
    '42834') REPLY='ꝓ' ;;
    '42836') REPLY='ꝕ' ;;
    '42838') REPLY='ꝗ' ;;
    '42840') REPLY='ꝙ' ;;
    '42842') REPLY='ꝛ' ;;
    '42844') REPLY='ꝝ' ;;
    '42846') REPLY='ꝟ' ;;
    '42848') REPLY='ꝡ' ;;
    '42850') REPLY='ꝣ' ;;
    '42852') REPLY='ꝥ' ;;
    '42854') REPLY='ꝧ' ;;
    '42856') REPLY='ꝩ' ;;
    '42858') REPLY='ꝫ' ;;
    '42860') REPLY='ꝭ' ;;
    '42862') REPLY='ꝯ' ;;
    '42873') REPLY='ꝺ' ;;
    '42875') REPLY='ꝼ' ;;
    '42877') REPLY='ᵹ' ;;
    '42878') REPLY='ꝿ' ;;
    '42880') REPLY='ꞁ' ;;
    '42882') REPLY='ꞃ' ;;
    '42884') REPLY='ꞅ' ;;
    '42886') REPLY='ꞇ' ;;
    '42891') REPLY='ꞌ' ;;
    '42893') REPLY='ɥ' ;;
    '42896') REPLY='ꞑ' ;;
    '42898') REPLY='ꞓ' ;;
    '42902') REPLY='ꞗ' ;;
    '42904') REPLY='ꞙ' ;;
    '42906') REPLY='ꞛ' ;;
    '42908') REPLY='ꞝ' ;;
    '42910') REPLY='ꞟ' ;;
    '42912') REPLY='ꞡ' ;;
    '42914') REPLY='ꞣ' ;;
    '42916') REPLY='ꞥ' ;;
    '42918') REPLY='ꞧ' ;;
    '42920') REPLY='ꞩ' ;;
    '42922') REPLY='ɦ' ;;
    '42923') REPLY='ɜ' ;;
    '42924') REPLY='ɡ' ;;
    '42925') REPLY='ɬ' ;;
    '42926') REPLY='ɪ' ;;
    '42928') REPLY='ʞ' ;;
    '42929') REPLY='ʇ' ;;
    '42930') REPLY='ʝ' ;;
    '42931') REPLY='ꭓ' ;;
    '42932') REPLY='ꞵ' ;;
    '42934') REPLY='ꞷ' ;;
    '42936') REPLY='ꞹ' ;;
    '42938') REPLY='ꞻ' ;;
    '42940') REPLY='ꞽ' ;;
    '42942') REPLY='ꞿ' ;;
    '42944') REPLY='ꟁ' ;;
    '42946') REPLY='ꟃ' ;;
    '42948') REPLY='ꞔ' ;;
    '42949') REPLY='ʂ' ;;
    '42950') REPLY='ᶎ' ;;
    '42951') REPLY='ꟈ' ;;
    '42953') REPLY='ꟊ' ;;
    '42955') REPLY='ɤ' ;;
    '42956') REPLY='ꟍ' ;;
    '42958') REPLY='꟏' ;;
    '42960') REPLY='ꟑ' ;;
    '42962') REPLY='ꟓ' ;;
    '42964') REPLY='ꟕ' ;;
    '42966') REPLY='ꟗ' ;;
    '42968') REPLY='ꟙ' ;;
    '42970') REPLY='ꟛ' ;;
    '42972') REPLY='ƛ' ;;
    '42997') REPLY='ꟶ' ;;
    '65313') REPLY='ａ' ;;
    '65314') REPLY='ｂ' ;;
    '65315') REPLY='ｃ' ;;
    '65316') REPLY='ｄ' ;;
    '65317') REPLY='ｅ' ;;
    '65318') REPLY='ｆ' ;;
    '65319') REPLY='ｇ' ;;
    '65320') REPLY='ｈ' ;;
    '65321') REPLY='ｉ' ;;
    '65322') REPLY='ｊ' ;;
    '65323') REPLY='ｋ' ;;
    '65324') REPLY='ｌ' ;;
    '65325') REPLY='ｍ' ;;
    '65326') REPLY='ｎ' ;;
    '65327') REPLY='ｏ' ;;
    '65328') REPLY='ｐ' ;;
    '65329') REPLY='ｑ' ;;
    '65330') REPLY='ｒ' ;;
    '65331') REPLY='ｓ' ;;
    '65332') REPLY='ｔ' ;;
    '65333') REPLY='ｕ' ;;
    '65334') REPLY='ｖ' ;;
    '65335') REPLY='ｗ' ;;
    '65336') REPLY='ｘ' ;;
    '65337') REPLY='ｙ' ;;
    '65338') REPLY='ｚ' ;;
    '66560') REPLY='𐐨' ;;
    '66561') REPLY='𐐩' ;;
    '66562') REPLY='𐐪' ;;
    '66563') REPLY='𐐫' ;;
    '66564') REPLY='𐐬' ;;
    '66565') REPLY='𐐭' ;;
    '66566') REPLY='𐐮' ;;
    '66567') REPLY='𐐯' ;;
    '66568') REPLY='𐐰' ;;
    '66569') REPLY='𐐱' ;;
    '66570') REPLY='𐐲' ;;
    '66571') REPLY='𐐳' ;;
    '66572') REPLY='𐐴' ;;
    '66573') REPLY='𐐵' ;;
    '66574') REPLY='𐐶' ;;
    '66575') REPLY='𐐷' ;;
    '66576') REPLY='𐐸' ;;
    '66577') REPLY='𐐹' ;;
    '66578') REPLY='𐐺' ;;
    '66579') REPLY='𐐻' ;;
    '66580') REPLY='𐐼' ;;
    '66581') REPLY='𐐽' ;;
    '66582') REPLY='𐐾' ;;
    '66583') REPLY='𐐿' ;;
    '66584') REPLY='𐑀' ;;
    '66585') REPLY='𐑁' ;;
    '66586') REPLY='𐑂' ;;
    '66587') REPLY='𐑃' ;;
    '66588') REPLY='𐑄' ;;
    '66589') REPLY='𐑅' ;;
    '66590') REPLY='𐑆' ;;
    '66591') REPLY='𐑇' ;;
    '66592') REPLY='𐑈' ;;
    '66593') REPLY='𐑉' ;;
    '66594') REPLY='𐑊' ;;
    '66595') REPLY='𐑋' ;;
    '66596') REPLY='𐑌' ;;
    '66597') REPLY='𐑍' ;;
    '66598') REPLY='𐑎' ;;
    '66599') REPLY='𐑏' ;;
    '66736') REPLY='𐓘' ;;
    '66737') REPLY='𐓙' ;;
    '66738') REPLY='𐓚' ;;
    '66739') REPLY='𐓛' ;;
    '66740') REPLY='𐓜' ;;
    '66741') REPLY='𐓝' ;;
    '66742') REPLY='𐓞' ;;
    '66743') REPLY='𐓟' ;;
    '66744') REPLY='𐓠' ;;
    '66745') REPLY='𐓡' ;;
    '66746') REPLY='𐓢' ;;
    '66747') REPLY='𐓣' ;;
    '66748') REPLY='𐓤' ;;
    '66749') REPLY='𐓥' ;;
    '66750') REPLY='𐓦' ;;
    '66751') REPLY='𐓧' ;;
    '66752') REPLY='𐓨' ;;
    '66753') REPLY='𐓩' ;;
    '66754') REPLY='𐓪' ;;
    '66755') REPLY='𐓫' ;;
    '66756') REPLY='𐓬' ;;
    '66757') REPLY='𐓭' ;;
    '66758') REPLY='𐓮' ;;
    '66759') REPLY='𐓯' ;;
    '66760') REPLY='𐓰' ;;
    '66761') REPLY='𐓱' ;;
    '66762') REPLY='𐓲' ;;
    '66763') REPLY='𐓳' ;;
    '66764') REPLY='𐓴' ;;
    '66765') REPLY='𐓵' ;;
    '66766') REPLY='𐓶' ;;
    '66767') REPLY='𐓷' ;;
    '66768') REPLY='𐓸' ;;
    '66769') REPLY='𐓹' ;;
    '66770') REPLY='𐓺' ;;
    '66771') REPLY='𐓻' ;;
    '66928') REPLY='𐖗' ;;
    '66929') REPLY='𐖘' ;;
    '66930') REPLY='𐖙' ;;
    '66931') REPLY='𐖚' ;;
    '66932') REPLY='𐖛' ;;
    '66933') REPLY='𐖜' ;;
    '66934') REPLY='𐖝' ;;
    '66935') REPLY='𐖞' ;;
    '66936') REPLY='𐖟' ;;
    '66937') REPLY='𐖠' ;;
    '66938') REPLY='𐖡' ;;
    '66940') REPLY='𐖣' ;;
    '66941') REPLY='𐖤' ;;
    '66942') REPLY='𐖥' ;;
    '66943') REPLY='𐖦' ;;
    '66944') REPLY='𐖧' ;;
    '66945') REPLY='𐖨' ;;
    '66946') REPLY='𐖩' ;;
    '66947') REPLY='𐖪' ;;
    '66948') REPLY='𐖫' ;;
    '66949') REPLY='𐖬' ;;
    '66950') REPLY='𐖭' ;;
    '66951') REPLY='𐖮' ;;
    '66952') REPLY='𐖯' ;;
    '66953') REPLY='𐖰' ;;
    '66954') REPLY='𐖱' ;;
    '66956') REPLY='𐖳' ;;
    '66957') REPLY='𐖴' ;;
    '66958') REPLY='𐖵' ;;
    '66959') REPLY='𐖶' ;;
    '66960') REPLY='𐖷' ;;
    '66961') REPLY='𐖸' ;;
    '66962') REPLY='𐖹' ;;
    '66964') REPLY='𐖻' ;;
    '66965') REPLY='𐖼' ;;
    '68736') REPLY='𐳀' ;;
    '68737') REPLY='𐳁' ;;
    '68738') REPLY='𐳂' ;;
    '68739') REPLY='𐳃' ;;
    '68740') REPLY='𐳄' ;;
    '68741') REPLY='𐳅' ;;
    '68742') REPLY='𐳆' ;;
    '68743') REPLY='𐳇' ;;
    '68744') REPLY='𐳈' ;;
    '68745') REPLY='𐳉' ;;
    '68746') REPLY='𐳊' ;;
    '68747') REPLY='𐳋' ;;
    '68748') REPLY='𐳌' ;;
    '68749') REPLY='𐳍' ;;
    '68750') REPLY='𐳎' ;;
    '68751') REPLY='𐳏' ;;
    '68752') REPLY='𐳐' ;;
    '68753') REPLY='𐳑' ;;
    '68754') REPLY='𐳒' ;;
    '68755') REPLY='𐳓' ;;
    '68756') REPLY='𐳔' ;;
    '68757') REPLY='𐳕' ;;
    '68758') REPLY='𐳖' ;;
    '68759') REPLY='𐳗' ;;
    '68760') REPLY='𐳘' ;;
    '68761') REPLY='𐳙' ;;
    '68762') REPLY='𐳚' ;;
    '68763') REPLY='𐳛' ;;
    '68764') REPLY='𐳜' ;;
    '68765') REPLY='𐳝' ;;
    '68766') REPLY='𐳞' ;;
    '68767') REPLY='𐳟' ;;
    '68768') REPLY='𐳠' ;;
    '68769') REPLY='𐳡' ;;
    '68770') REPLY='𐳢' ;;
    '68771') REPLY='𐳣' ;;
    '68772') REPLY='𐳤' ;;
    '68773') REPLY='𐳥' ;;
    '68774') REPLY='𐳦' ;;
    '68775') REPLY='𐳧' ;;
    '68776') REPLY='𐳨' ;;
    '68777') REPLY='𐳩' ;;
    '68778') REPLY='𐳪' ;;
    '68779') REPLY='𐳫' ;;
    '68780') REPLY='𐳬' ;;
    '68781') REPLY='𐳭' ;;
    '68782') REPLY='𐳮' ;;
    '68783') REPLY='𐳯' ;;
    '68784') REPLY='𐳰' ;;
    '68785') REPLY='𐳱' ;;
    '68786') REPLY='𐳲' ;;
    '68944') REPLY='𐵰' ;;
    '68945') REPLY='𐵱' ;;
    '68946') REPLY='𐵲' ;;
    '68947') REPLY='𐵳' ;;
    '68948') REPLY='𐵴' ;;
    '68949') REPLY='𐵵' ;;
    '68950') REPLY='𐵶' ;;
    '68951') REPLY='𐵷' ;;
    '68952') REPLY='𐵸' ;;
    '68953') REPLY='𐵹' ;;
    '68954') REPLY='𐵺' ;;
    '68955') REPLY='𐵻' ;;
    '68956') REPLY='𐵼' ;;
    '68957') REPLY='𐵽' ;;
    '68958') REPLY='𐵾' ;;
    '68959') REPLY='𐵿' ;;
    '68960') REPLY='𐶀' ;;
    '68961') REPLY='𐶁' ;;
    '68962') REPLY='𐶂' ;;
    '68963') REPLY='𐶃' ;;
    '68964') REPLY='𐶄' ;;
    '68965') REPLY='𐶅' ;;
    '71840') REPLY='𑣀' ;;
    '71841') REPLY='𑣁' ;;
    '71842') REPLY='𑣂' ;;
    '71843') REPLY='𑣃' ;;
    '71844') REPLY='𑣄' ;;
    '71845') REPLY='𑣅' ;;
    '71846') REPLY='𑣆' ;;
    '71847') REPLY='𑣇' ;;
    '71848') REPLY='𑣈' ;;
    '71849') REPLY='𑣉' ;;
    '71850') REPLY='𑣊' ;;
    '71851') REPLY='𑣋' ;;
    '71852') REPLY='𑣌' ;;
    '71853') REPLY='𑣍' ;;
    '71854') REPLY='𑣎' ;;
    '71855') REPLY='𑣏' ;;
    '71856') REPLY='𑣐' ;;
    '71857') REPLY='𑣑' ;;
    '71858') REPLY='𑣒' ;;
    '71859') REPLY='𑣓' ;;
    '71860') REPLY='𑣔' ;;
    '71861') REPLY='𑣕' ;;
    '71862') REPLY='𑣖' ;;
    '71863') REPLY='𑣗' ;;
    '71864') REPLY='𑣘' ;;
    '71865') REPLY='𑣙' ;;
    '71866') REPLY='𑣚' ;;
    '71867') REPLY='𑣛' ;;
    '71868') REPLY='𑣜' ;;
    '71869') REPLY='𑣝' ;;
    '71870') REPLY='𑣞' ;;
    '71871') REPLY='𑣟' ;;
    '93760') REPLY='𖹠' ;;
    '93761') REPLY='𖹡' ;;
    '93762') REPLY='𖹢' ;;
    '93763') REPLY='𖹣' ;;
    '93764') REPLY='𖹤' ;;
    '93765') REPLY='𖹥' ;;
    '93766') REPLY='𖹦' ;;
    '93767') REPLY='𖹧' ;;
    '93768') REPLY='𖹨' ;;
    '93769') REPLY='𖹩' ;;
    '93770') REPLY='𖹪' ;;
    '93771') REPLY='𖹫' ;;
    '93772') REPLY='𖹬' ;;
    '93773') REPLY='𖹭' ;;
    '93774') REPLY='𖹮' ;;
    '93775') REPLY='𖹯' ;;
    '93776') REPLY='𖹰' ;;
    '93777') REPLY='𖹱' ;;
    '93778') REPLY='𖹲' ;;
    '93779') REPLY='𖹳' ;;
    '93780') REPLY='𖹴' ;;
    '93781') REPLY='𖹵' ;;
    '93782') REPLY='𖹶' ;;
    '93783') REPLY='𖹷' ;;
    '93784') REPLY='𖹸' ;;
    '93785') REPLY='𖹹' ;;
    '93786') REPLY='𖹺' ;;
    '93787') REPLY='𖹻' ;;
    '93788') REPLY='𖹼' ;;
    '93789') REPLY='𖹽' ;;
    '93790') REPLY='𖹾' ;;
    '93791') REPLY='𖹿' ;;
    '93856') REPLY='𖺻' ;;
    '93857') REPLY='𖺼' ;;
    '93858') REPLY='𖺽' ;;
    '93859') REPLY='𖺾' ;;
    '93860') REPLY='𖺿' ;;
    '93861') REPLY='𖻀' ;;
    '93862') REPLY='𖻁' ;;
    '93863') REPLY='𖻂' ;;
    '93864') REPLY='𖻃' ;;
    '93865') REPLY='𖻄' ;;
    '93866') REPLY='𖻅' ;;
    '93867') REPLY='𖻆' ;;
    '93868') REPLY='𖻇' ;;
    '93869') REPLY='𖻈' ;;
    '93870') REPLY='𖻉' ;;
    '93871') REPLY='𖻊' ;;
    '93872') REPLY='𖻋' ;;
    '93873') REPLY='𖻌' ;;
    '93874') REPLY='𖻍' ;;
    '93875') REPLY='𖻎' ;;
    '93876') REPLY='𖻏' ;;
    '93877') REPLY='𖻐' ;;
    '93878') REPLY='𖻑' ;;
    '93879') REPLY='𖻒' ;;
    '93880') REPLY='𖻓' ;;
    '125184') REPLY='𞤢' ;;
    '125185') REPLY='𞤣' ;;
    '125186') REPLY='𞤤' ;;
    '125187') REPLY='𞤥' ;;
    '125188') REPLY='𞤦' ;;
    '125189') REPLY='𞤧' ;;
    '125190') REPLY='𞤨' ;;
    '125191') REPLY='𞤩' ;;
    '125192') REPLY='𞤪' ;;
    '125193') REPLY='𞤫' ;;
    '125194') REPLY='𞤬' ;;
    '125195') REPLY='𞤭' ;;
    '125196') REPLY='𞤮' ;;
    '125197') REPLY='𞤯' ;;
    '125198') REPLY='𞤰' ;;
    '125199') REPLY='𞤱' ;;
    '125200') REPLY='𞤲' ;;
    '125201') REPLY='𞤳' ;;
    '125202') REPLY='𞤴' ;;
    '125203') REPLY='𞤵' ;;
    '125204') REPLY='𞤶' ;;
    '125205') REPLY='𞤷' ;;
    '125206') REPLY='𞤸' ;;
    '125207') REPLY='𞤹' ;;
    '125208') REPLY='𞤺' ;;
    '125209') REPLY='𞤻' ;;
    '125210') REPLY='𞤼' ;;
    '125211') REPLY='𞤽' ;;
    '125212') REPLY='𞤾' ;;
    '125213') REPLY='𞤿' ;;
    '125214') REPLY='𞥀' ;;
    '125215') REPLY='𞥁' ;;
    '125216') REPLY='𞥂' ;;
    '125217') REPLY='𞥃' ;;
    *) return 1 ;;
  esac
}

# Code point decimal no ASCII cuya mayúscula son letras ASCII (ı -> I, ﬆ -> ST).
_emoji_upper_ascii_code_point() {
  case $1 in
    '223') REPLY='SS' ;;
    '305') REPLY='I' ;;
    '383') REPLY='S' ;;
    '64256') REPLY='FF' ;;
    '64257') REPLY='FI' ;;
    '64258') REPLY='FL' ;;
    '64259') REPLY='FFI' ;;
    '64260') REPLY='FFL' ;;
    '64261'|'64262') REPLY='ST' ;;
    *) return 1 ;;
  esac
}

EMOJI_PRESENTATION_STARTS=(
  8986 9193 9200 9203 9725 9748 9800 9855 9875 9889 9898 9917 9924 9934 9940 9962 9970 9973 9978 9981 9989 9994
  10024 10060 10062 10067 10071 10133 10160 10175 11035 11088 11093 126980 127183 127374 127377 127462 127489
  127514 127535 127538 127544 127568 127744 127789 127799 127870 127904 127951 127968 127988 127992 128064
  128066 128255 128331 128336 128378 128405 128420 128507 128640 128716 128720 128725 128732 128747 128756
  128992 129008 129292 129340 129351 129648 129664 129678 129736 129741 129759 129775
)
EMOJI_PRESENTATION_ENDS=(
  8987 9196 9200 9203 9726 9749 9811 9855 9875 9889 9899 9918 9925 9934 9940 9962 9971 9973 9978 9981 9989 9995
  10024 10060 10062 10069 10071 10135 10160 10175 11036 11088 11093 126980 127183 127374 127386 127487 127489
  127514 127535 127542 127546 127569 127776 127797 127868 127891 127946 127955 127984 127988 128062 128064
  128252 128317 128334 128359 128378 128406 128420 128591 128709 128716 128722 128728 128735 128748 128764
  129003 129008 129338 129349 129535 129660 129674 129734 129736 129756 129770 129784
)

EMOJI_PICTOGRAPHIC_STARTS=(
  169 174 8252 8265 8482 8505 8596 8617 8986 9000 9167 9193 9208 9410 9642 9654 9664 9723 9728 9742 9745 9748
  9752 9757 9760 9762 9766 9770 9774 9784 9792 9794 9800 9823 9827 9829 9832 9851 9854 9874 9881 9883 9888 9895
  9898 9904 9917 9924 9928 9934 9937 9939 9961 9968 9975 9981 9986 9989 9992 9999 10002 10004 10006 10013 10017
  10024 10035 10052 10055 10060 10062 10067 10071 10083 10133 10145 10160 10175 10548 11013 11035 11088 11093
  12336 12349 12951 12953 126980 127020 127124 127151 127168 127183 127222 127344 127358 127374 127377 127406
  127489 127514 127535 127538 127548 127561 127590 127780 127894 127897 127902 127987 127991 128000 128255
  128329 128336 128367 128371 128391 128394 128400 128405 128420 128424 128433 128444 128450 128465 128476
  128481 128483 128488 128495 128499 128506 128640 128715 128725 128745 128747 128755 128986 129036 129096
  129114 129160 129198 129212 129218 129241 129292 129340 129351 129624 129646 130048
)
EMOJI_PICTOGRAPHIC_ENDS=(
  169 174 8252 8265 8482 8505 8601 8618 8987 9000 9167 9203 9210 9410 9643 9654 9664 9726 9732 9742 9745 9749
  9752 9757 9760 9763 9766 9770 9775 9786 9792 9794 9811 9824 9827 9830 9832 9851 9855 9879 9881 9884 9889 9895
  9899 9905 9918 9925 9928 9935 9937 9940 9962 9973 9978 9981 9986 9989 9997 9999 10002 10004 10006 10013 10017
  10024 10036 10052 10055 10060 10062 10069 10071 10084 10135 10145 10160 10175 10549 11015 11036 11088 11093
  12336 12349 12951 12953 126980 127023 127135 127152 127168 127184 127231 127345 127359 127374 127386 127487
  127503 127514 127535 127546 127551 127583 127777 127891 127895 127899 127984 127989 127994 128253 128317
  128334 128359 128368 128378 128391 128397 128400 128406 128421 128424 128434 128444 128452 128467 128478
  128481 128483 128488 128495 128499 128591 128709 128722 128741 128745 128752 128767 129023 129039 129103
  129119 129167 129199 129215 129231 129279 129338 129349 129535 129631 129791 131069
)

EMOJI_EXTEND_STARTS=(
  768 1155 1425 1471 1473 1476 1479 1552 1611 1648 1750 1759 1767 1770 1809 1840 1958 2027 2045 2070 2075 2085
  2089 2137 2199 2250 2275 2362 2364 2369 2381 2385 2402 2433 2492 2494 2497 2509 2519 2530 2558 2561 2620 2625
  2631 2635 2641 2672 2677 2689 2748 2753 2759 2765 2786 2810 2817 2876 2878 2881 2893 2901 2914 2946 3006 3008
  3021 3031 3072 3076 3132 3134 3142 3146 3157 3170 3201 3260 3263 3266 3270 3274 3285 3298 3328 3387 3390 3393
  3405 3415 3426 3457 3530 3535 3538 3542 3551 3633 3636 3655 3761 3764 3784 3864 3893 3895 3897 3953 3968 3974
  3981 3993 4038 4141 4146 4153 4157 4184 4190 4209 4226 4229 4237 4253 4957 5906 5938 5970 6002 6068 6071 6086
  6089 6109 6155 6159 6277 6313 6432 6439 6450 6457 6679 6683 6742 6744 6752 6754 6757 6771 6783 6832 6880 6912
  6964 6978 7019 7040 7074 7080 7142 7144 7149 7151 7212 7222 7376 7380 7394 7405 7412 7416 7616 8204 8400 11503
  11647 11744 12330 12441 42607 42612 42654 42736 43010 43014 43019 43045 43052 43204 43232 43263 43302 43335
  43347 43392 43443 43446 43452 43456 43493 43561 43569 43573 43587 43596 43644 43696 43698 43703 43710 43713
  43756 43766 44005 44008 44013 64286 65024 65056 65438 66045 66272 66422 68097 68101 68108 68152 68159 68325
  68900 68969 69291 69370 69446 69506 69633 69688 69744 69747 69759 69811 69817 69826 69888 69927 69933 70003
  70016 70070 70080 70089 70095 70191 70196 70206 70209 70367 70371 70400 70459 70462 70464 70477 70487 70502
  70512 70584 70587 70594 70597 70599 70606 70610 70625 70712 70722 70726 70750 70832 70835 70842 70845 70847
  70850 71087 71090 71100 71103 71132 71219 71229 71231 71339 71341 71344 71453 71455 71458 71463 71727 71737
  71984 71995 72003 72148 72154 72160 72193 72243 72251 72263 72273 72281 72330 72344 72544 72546 72550 72752
  72760 72767 72850 72874 72882 72885 73009 73018 73020 73023 73031 73104 73109 73111 73459 73472 73526 73536
  73562 78912 78919 90398 90413 92912 92976 94031 94095 94180 94192 113821 118528 118576 119141 119149 119163
  119173 119210 119362 121344 121403 121461 121476 121499 121505 122880 122888 122907 122915 122918 123023
  123184 123566 123628 124140 124398 124643 124646 124654 124661 125136 125252 127995 917536 917760
)
EMOJI_EXTEND_ENDS=(
  879 1161 1469 1471 1474 1477 1479 1562 1631 1648 1756 1764 1768 1773 1809 1866 1968 2035 2045 2073 2083 2087
  2093 2139 2207 2273 2306 2362 2364 2376 2381 2391 2403 2433 2492 2494 2500 2509 2519 2531 2558 2562 2620 2626
  2632 2637 2641 2673 2677 2690 2748 2757 2760 2765 2787 2815 2817 2876 2879 2884 2893 2903 2915 2946 3006 3008
  3021 3031 3072 3076 3132 3136 3144 3149 3158 3171 3201 3260 3264 3266 3272 3277 3286 3299 3329 3388 3390 3396
  3405 3415 3427 3457 3530 3535 3540 3542 3551 3633 3642 3662 3761 3772 3790 3865 3893 3895 3897 3966 3972 3975
  3991 4028 4038 4144 4151 4154 4158 4185 4192 4212 4226 4230 4237 4253 4959 5909 5940 5971 6003 6069 6077 6086
  6099 6109 6157 6159 6278 6313 6434 6440 6450 6459 6680 6683 6742 6750 6752 6754 6764 6780 6783 6877 6891 6915
  6973 6980 7027 7041 7077 7085 7142 7145 7149 7155 7219 7223 7378 7392 7400 7405 7412 7417 7679 8204 8432 11505
  11647 11775 12335 12442 42610 42621 42655 42737 43010 43014 43019 43046 43052 43205 43249 43263 43309 43345
  43347 43394 43443 43449 43453 43456 43493 43566 43570 43574 43587 43596 43644 43696 43700 43704 43711 43713
  43757 43766 44005 44008 44013 64286 65039 65071 65439 66045 66272 66426 68099 68102 68111 68154 68159 68326
  68903 68973 69292 69375 69456 69509 69633 69702 69744 69748 69761 69814 69818 69826 69890 69931 69940 70003
  70017 70078 70080 70092 70095 70193 70199 70206 70209 70367 70378 70401 70460 70462 70464 70477 70487 70508
  70516 70584 70592 70594 70597 70601 70608 70610 70626 70719 70724 70726 70750 70832 70840 70842 70845 70848
  70851 71087 71093 71101 71104 71133 71226 71229 71232 71339 71341 71351 71453 71455 71461 71467 71735 71738
  71984 71998 72003 72151 72155 72160 72202 72248 72254 72263 72278 72283 72342 72345 72544 72548 72550 72758
  72765 72767 72871 72880 72883 72886 73014 73018 73021 73029 73031 73105 73109 73111 73460 73473 73530 73538
  73562 78912 78933 90409 90415 92916 92982 94031 94098 94180 94193 113822 118573 118598 119145 119154 119170
  119179 119213 119364 121398 121452 121461 121476 121503 121519 122886 122904 122913 122916 122922 123023
  123190 123566 123631 124143 124399 124643 124646 124655 124661 125142 125258 127999 917631 917999
)

EMOJI_WORD_STARTS=(
  48 65 97 170 178 181 185 188 192 216 248 710 736 748 750 880 886 890 895 902 904 908 910 931 1015 1162 1329
  1369 1376 1488 1519 1568 1632 1646 1649 1749 1765 1774 1791 1808 1810 1869 1969 1984 2036 2042 2048 2074 2084
  2088 2112 2144 2160 2185 2208 2308 2365 2384 2392 2406 2417 2437 2447 2451 2474 2482 2486 2493 2510 2524 2527
  2534 2548 2556 2565 2575 2579 2602 2610 2613 2616 2649 2654 2662 2674 2693 2703 2707 2730 2738 2741 2749 2768
  2784 2790 2809 2821 2831 2835 2858 2866 2869 2877 2908 2911 2918 2929 2947 2949 2958 2962 2969 2972 2974 2979
  2984 2990 3024 3046 3077 3086 3090 3114 3133 3160 3164 3168 3174 3192 3200 3205 3214 3218 3242 3253 3261 3292
  3296 3302 3313 3332 3342 3346 3389 3406 3412 3416 3430 3450 3461 3482 3507 3517 3520 3558 3585 3634 3648 3664
  3713 3716 3718 3724 3749 3751 3762 3773 3776 3782 3792 3804 3840 3872 3904 3913 3976 4096 4159 4176 4186 4193
  4197 4206 4213 4238 4240 4256 4295 4301 4304 4348 4682 4688 4696 4698 4704 4746 4752 4786 4792 4800 4802 4808
  4824 4882 4888 4969 4992 5024 5112 5121 5743 5761 5792 5870 5888 5919 5952 5984 5998 6016 6103 6108 6112 6128
  6160 6176 6272 6279 6314 6320 6400 6470 6512 6528 6576 6608 6656 6688 6784 6800 6823 6917 6981 6992 7043 7086
  7168 7232 7245 7296 7312 7357 7401 7406 7413 7418 7424 7680 7960 7968 8008 8016 8025 8027 8029 8031 8064 8118
  8126 8130 8134 8144 8150 8160 8178 8182 8304 8308 8319 8336 8450 8455 8458 8469 8473 8484 8486 8488 8490 8495
  8508 8517 8526 8528 9312 9450 10102 11264 11499 11506 11517 11520 11559 11565 11568 11631 11648 11680 11688
  11696 11704 11712 11720 11728 11736 11823 12293 12321 12337 12344 12353 12445 12449 12540 12549 12593 12690
  12704 12784 12832 12872 12881 12928 12977 13312 19968 42192 42240 42512 42560 42623 42656 42775 42786 42891
  42993 43011 43015 43020 43056 43072 43138 43216 43250 43259 43261 43264 43312 43360 43396 43471 43488 43494
  43520 43584 43588 43600 43616 43642 43646 43697 43701 43705 43712 43714 43739 43744 43762 43777 43785 43793
  43808 43816 43824 43868 43888 44016 44032 55216 55243 63744 64112 64256 64275 64285 64287 64298 64312 64318
  64320 64323 64326 64467 64848 64914 65008 65136 65142 65296 65313 65345 65382 65474 65482 65490 65498 65536
  65549 65576 65596 65599 65616 65664 65799 65856 65930 66176 66208 66273 66304 66349 66384 66432 66464 66504
  66513 66560 66720 66736 66776 66816 66864 66928 66940 66956 66964 66967 66979 66995 67003 67008 67072 67392
  67424 67456 67463 67506 67584 67592 67594 67639 67644 67647 67672 67705 67751 67808 67828 67835 67872 67904
  67968 68028 68050 68112 68117 68121 68160 68192 68224 68288 68297 68331 68352 68416 68440 68472 68521 68608
  68736 68800 68858 68912 68928 68975 69216 69248 69296 69314 69376 69424 69457 69488 69552 69600 69635 69714
  69745 69749 69763 69840 69872 69891 69942 69956 69959 69968 70006 70019 70081 70096 70108 70113 70144 70163
  70207 70272 70280 70282 70287 70303 70320 70384 70405 70415 70419 70442 70450 70453 70461 70480 70493 70528
  70539 70542 70544 70583 70609 70611 70656 70727 70736 70751 70784 70852 70855 70864 71040 71128 71168 71236
  71248 71296 71352 71360 71376 71424 71472 71488 71680 71840 71935 71945 71948 71957 71960 71999 72001 72016
  72096 72106 72161 72163 72192 72203 72250 72272 72284 72349 72368 72640 72688 72704 72714 72768 72784 72818
  72960 72968 72971 73030 73040 73056 73063 73066 73112 73120 73136 73184 73440 73474 73476 73490 73552 73648
  73664 73728 74752 74880 77712 77824 78913 78944 82944 90368 90416 92160 92736 92768 92784 92864 92880 92928
  92992 93008 93019 93027 93053 93504 93552 93760 93856 93883 93952 94032 94099 94176 94179 94194 94208 101631
  101760 110576 110581 110589 110592 110898 110928 110933 110948 110960 113664 113776 113792 113808 118000
  119488 119520 119648 119808 119894 119966 119970 119973 119977 119982 119995 119997 120005 120071 120077
  120086 120094 120123 120128 120134 120138 120146 120488 120514 120540 120572 120598 120630 120656 120688
  120714 120746 120772 120782 122624 122661 122928 123136 123191 123200 123214 123536 123584 123632 124112
  124144 124368 124400 124608 124640 124644 124647 124656 124670 124896 124904 124909 124912 124928 125127
  125184 125259 125264 126065 126125 126129 126209 126255 126464 126469 126497 126500 126503 126505 126516
  126521 126523 126530 126535 126537 126539 126541 126545 126548 126551 126553 126555 126557 126559 126561
  126564 126567 126572 126580 126585 126590 126592 126603 126625 126629 126635 127232 130032 131072 173824
  178208 183984 191472 194560 196608 201552
)
EMOJI_WORD_ENDS=(
  57 90 122 170 179 181 186 190 214 246 705 721 740 748 750 884 887 893 895 902 906 908 929 1013 1153 1327 1366
  1369 1416 1514 1522 1610 1641 1647 1747 1749 1766 1788 1791 1808 1839 1957 1969 2026 2037 2042 2069 2074 2084
  2088 2136 2154 2183 2191 2249 2361 2365 2384 2401 2415 2432 2444 2448 2472 2480 2482 2489 2493 2510 2525 2529
  2545 2553 2556 2570 2576 2600 2608 2611 2614 2617 2652 2654 2671 2676 2701 2705 2728 2736 2739 2745 2749 2768
  2785 2799 2809 2828 2832 2856 2864 2867 2873 2877 2909 2913 2927 2935 2947 2954 2960 2965 2970 2972 2975 2980
  2986 3001 3024 3058 3084 3088 3112 3129 3133 3162 3165 3169 3183 3198 3200 3212 3216 3240 3251 3257 3261 3294
  3297 3311 3314 3340 3344 3386 3389 3406 3414 3425 3448 3455 3478 3505 3515 3517 3526 3567 3632 3635 3654 3673
  3714 3716 3722 3747 3749 3760 3763 3773 3780 3782 3801 3807 3840 3891 3911 3948 3980 4138 4169 4181 4189 4193
  4198 4208 4225 4238 4249 4293 4295 4301 4346 4680 4685 4694 4696 4701 4744 4749 4784 4789 4798 4800 4805 4822
  4880 4885 4954 4988 5007 5109 5117 5740 5759 5786 5866 5880 5905 5937 5969 5996 6000 6067 6103 6108 6121 6137
  6169 6264 6276 6312 6314 6389 6430 6509 6516 6571 6601 6618 6678 6740 6793 6809 6823 6963 6988 7001 7072 7141
  7203 7241 7293 7306 7354 7359 7404 7411 7414 7418 7615 7957 7965 8005 8013 8023 8025 8027 8029 8061 8116 8124
  8126 8132 8140 8147 8155 8172 8180 8188 8305 8313 8329 8348 8450 8455 8467 8469 8477 8484 8486 8488 8493 8505
  8511 8521 8526 8585 9371 9471 10131 11492 11502 11507 11517 11557 11559 11565 11623 11631 11670 11686 11694
  11702 11710 11718 11726 11734 11742 11823 12295 12329 12341 12348 12438 12447 12538 12543 12591 12686 12693
  12735 12799 12841 12879 12895 12937 12991 19903 42124 42237 42508 42539 42606 42653 42735 42783 42888 42972
  43009 43013 43018 43042 43061 43123 43187 43225 43255 43259 43262 43301 43334 43388 43442 43481 43492 43518
  43560 43586 43595 43609 43638 43642 43695 43697 43702 43709 43712 43714 43741 43754 43764 43782 43790 43798
  43814 43822 43866 43881 44002 44025 55203 55238 55291 64109 64217 64262 64279 64285 64296 64310 64316 64318
  64321 64324 64433 64829 64911 64967 65019 65140 65276 65305 65338 65370 65470 65479 65487 65495 65500 65547
  65574 65594 65597 65613 65629 65786 65843 65912 65931 66204 66256 66299 66339 66378 66421 66461 66499 66511
  66517 66717 66729 66771 66811 66855 66915 66938 66954 66962 66965 66977 66993 67001 67004 67059 67382 67413
  67431 67461 67504 67514 67589 67592 67637 67640 67644 67669 67702 67742 67759 67826 67829 67867 67897 67929
  68023 68047 68096 68115 68119 68149 68168 68222 68255 68295 68324 68335 68405 68437 68466 68497 68527 68680
  68786 68850 68899 68921 68965 68997 69246 69289 69297 69319 69415 69445 69460 69505 69579 69622 69687 69743
  69746 69749 69807 69864 69881 69926 69951 69956 69959 70002 70006 70066 70084 70106 70108 70132 70161 70187
  70208 70278 70280 70285 70301 70312 70366 70393 70412 70416 70440 70448 70451 70457 70461 70480 70497 70537
  70539 70542 70581 70583 70609 70611 70708 70730 70745 70753 70831 70853 70855 70873 71086 71131 71215 71236
  71257 71338 71352 71369 71395 71450 71483 71494 71723 71922 71942 71945 71955 71958 71983 71999 72001 72025
  72103 72144 72161 72163 72192 72242 72250 72272 72329 72349 72440 72672 72697 72712 72750 72768 72812 72847
  72966 72969 73008 73030 73049 73061 73064 73097 73112 73129 73179 73193 73458 73474 73488 73523 73561 73648
  73684 74649 74862 75075 77808 78895 78918 82938 83526 90397 90425 92728 92766 92777 92862 92873 92909 92975
  92995 93017 93025 93047 93071 93548 93561 93846 93880 93907 94026 94032 94111 94177 94179 94198 101589 101662
  101874 110579 110587 110590 110882 110898 110930 110933 110951 111355 113770 113788 113800 113817 118009
  119507 119539 119672 119892 119964 119967 119970 119974 119980 119993 119995 120003 120069 120074 120084
  120092 120121 120126 120132 120134 120144 120485 120512 120538 120570 120596 120628 120654 120686 120712
  120744 120770 120779 120831 122654 122666 122989 123180 123197 123209 123214 123565 123627 123641 124139
  124153 124397 124410 124638 124642 124645 124653 124660 124671 124902 124907 124910 124926 125124 125135
  125251 125259 125273 126123 126127 126132 126253 126269 126467 126495 126498 126500 126503 126514 126519
  126521 126523 126530 126535 126537 126539 126543 126546 126548 126551 126553 126555 126557 126559 126562
  126564 126570 126578 126583 126588 126590 126601 126619 126627 126633 126651 127244 130041 173791 178205
  183981 191456 192093 195101 201546 210041
)

EMOJI_WHITESPACE_STARTS=(
  9 32 160 5760 8192 8232 8239 8287 12288 65279
)
EMOJI_WHITESPACE_ENDS=(
  13 32 160 5760 8202 8233 8239 8287 12288 65279
)

EMOJI_DIACRITIC_STARTS=(
  94 96 168 175 180 183 688 848 861 884 890 900 1155 1369 1425 1471 1473 1476 1479 1611 1623 1759 1765 1770 1840
  1958 2027 2072 2200 2249 2275 2364 2381 2385 2417 2492 2509 2620 2637 2748 2765 2813 2876 2893 2901 3021 3132
  3149 3260 3277 3387 3405 3530 3642 3655 3662 3770 3784 3864 3893 3895 3897 3902 3970 3974 4038 4151 4153 4195
  4201 4231 4239 4250 4957 5908 5940 6089 6109 6457 6752 6773 6783 6832 6849 6863 6880 6964 6980 7019 7082 7142
  7154 7222 7288 7376 7405 7412 7415 7468 7579 7620 7669 8125 8127 8141 8157 8173 8189 11503 11823 12330 12441
  12540 42607 42620 42623 42652 42736 42752 42888 42993 43000 43014 43052 43204 43232 43307 43347 43443 43456
  43493 43643 43711 43766 43867 43881 44012 64286 65056 65342 65344 65392 65438 65507 66272 67456 67463 67506
  68152 68159 68325 68898 68942 68969 69370 69373 69446 69506 69702 69744 69817 69939 70003 70080 70090 70197
  70377 70459 70477 70502 70512 70606 70610 70625 70722 70726 70850 71103 71231 71350 71467 71737 71997 72003
  72160 72244 72263 72345 72767 73026 73028 73111 73177 73537 73562 78919 90415 92912 92976 93547 94095 94192
  110576 110581 110589 118528 118576 119143 119149 119163 119173 119210 122928 123184 123566 123628 124398
  125136 125252 125256
)
EMOJI_DIACRITIC_ENDS=(
  94 96 168 175 180 184 846 855 866 885 890 901 1159 1369 1469 1471 1474 1477 1479 1618 1624 1760 1766 1772 1866
  1968 2037 2073 2207 2258 2302 2364 2381 2388 2417 2492 2509 2620 2637 2748 2765 2815 2876 2893 2901 3021 3132
  3149 3260 3277 3388 3405 3530 3642 3660 3662 3770 3788 3865 3893 3895 3897 3903 3972 3975 4038 4151 4154 4196
  4205 4237 4239 4251 4959 5909 5940 6099 6109 6459 6752 6780 6783 6846 6859 6877 6891 6964 6980 7027 7083 7142
  7155 7223 7293 7400 7405 7412 7417 7530 7614 7631 7679 8125 8129 8143 8159 8175 8190 11505 11823 12335 12444
  12540 42607 42621 42623 42653 42737 42785 42890 42993 43001 43014 43052 43204 43249 43310 43347 43443 43456
  43493 43645 43714 43766 43871 43883 44013 64286 65071 65342 65344 65392 65439 65507 66272 67461 67504 67514
  68154 68159 68326 68903 68942 68973 69370 69375 69456 69509 69702 69744 69818 69940 70003 70080 70092 70198
  70378 70460 70477 70508 70516 70608 70611 70626 70722 70726 70851 71104 71231 71351 71467 71738 71998 72003
  72160 72244 72263 72345 72767 73026 73029 73111 73177 73538 73562 78933 90415 92916 92982 93548 94111 94193
  110579 110587 110590 118573 118598 119145 119154 119170 119179 119213 122989 123190 123566 123631 124399
  125142 125254 125258
)

EMOJI_CASED_STARTS=(
  65 97 170 181 186 192 216 248 444 452 662 704 736 837 880 886 890 895 902 904 908 910 931 1015 1162 1329 1376
  4256 4295 4301 4304 4348 5024 5112 7296 7312 7357 7424 7680 7960 7968 8008 8016 8025 8027 8029 8031 8064 8118
  8126 8130 8134 8144 8150 8160 8178 8182 8305 8319 8336 8450 8455 8458 8469 8473 8484 8486 8488 8490 8495 8505
  8508 8517 8526 8544 8579 9398 11264 11499 11506 11520 11559 11565 42560 42624 42786 42891 42896 42993 43000
  43824 43868 43888 64256 64275 65313 65345 66560 66736 66776 66928 66940 66956 66964 66967 66979 66995 67003
  67456 67459 67463 67506 68736 68800 68944 68976 71840 93760 93856 93883 119808 119894 119966 119970 119973
  119977 119982 119995 119997 120005 120071 120077 120086 120094 120123 120128 120134 120138 120146 120488
  120514 120540 120572 120598 120630 120656 120688 120714 120746 120772 122624 122635 122661 122928 125184
  127280 127312 127344
)
EMOJI_CASED_ENDS=(
  90 122 170 181 186 214 246 442 447 659 696 705 740 837 883 887 893 895 902 906 908 929 1013 1153 1327 1366
  1416 4293 4295 4301 4346 4351 5109 5117 7306 7354 7359 7615 7957 7965 8005 8013 8023 8025 8027 8029 8061 8116
  8124 8126 8132 8140 8147 8155 8172 8180 8188 8305 8319 8348 8450 8455 8467 8469 8477 8484 8486 8488 8493 8500
  8505 8511 8521 8526 8575 8580 9449 11492 11502 11507 11557 11559 11565 42605 42653 42887 42894 42972 42998
  43002 43866 43881 43967 64262 64279 65338 65370 66639 66771 66811 66938 66954 66962 66965 66977 66993 67001
  67004 67456 67461 67504 67514 68786 68850 68965 68997 71903 93823 93880 93907 119892 119964 119967 119970
  119974 119980 119993 119995 120003 120069 120074 120084 120092 120121 120126 120132 120134 120144 120485
  120512 120538 120570 120596 120628 120654 120686 120712 120744 120770 120779 122633 122654 122666 122989
  125251 127305 127337 127369
)

EMOJI_CASE_IGNORABLE_STARTS=(
  39 46 58 94 96 168 173 175 180 183 688 884 890 900 903 1155 1369 1375 1425 1471 1473 1476 1479 1524 1536 1552
  1564 1600 1611 1648 1750 1759 1770 1807 1809 1840 1958 2027 2042 2045 2070 2137 2184 2192 2199 2249 2362 2364
  2369 2381 2385 2402 2417 2433 2492 2497 2509 2530 2558 2561 2620 2625 2631 2635 2641 2672 2677 2689 2748 2753
  2759 2765 2786 2810 2817 2876 2879 2881 2893 2901 2914 2946 3008 3021 3072 3076 3132 3134 3142 3146 3157 3170
  3201 3260 3263 3270 3276 3298 3328 3387 3393 3405 3426 3457 3530 3538 3542 3633 3636 3654 3761 3764 3782 3784
  3864 3893 3895 3897 3953 3968 3974 3981 3993 4038 4141 4146 4153 4157 4184 4190 4209 4226 4229 4237 4253 4348
  4957 5906 5938 5970 6002 6068 6071 6086 6089 6103 6109 6155 6211 6277 6313 6432 6439 6450 6457 6679 6683 6742
  6744 6752 6754 6757 6771 6783 6823 6832 6880 6912 6964 6966 6972 6978 7019 7040 7074 7080 7083 7142 7144 7149
  7151 7212 7222 7288 7376 7380 7394 7405 7412 7416 7468 7544 7579 8125 8127 8141 8157 8173 8189 8203 8216 8228
  8231 8234 8288 8294 8305 8319 8336 8400 11388 11503 11631 11647 11744 11823 12293 12330 12337 12347 12441
  12540 40981 42232 42508 42607 42612 42623 42652 42736 42752 42864 42888 42993 43000 43010 43014 43019 43045
  43052 43204 43232 43263 43302 43335 43392 43443 43446 43452 43471 43493 43561 43569 43573 43587 43596 43632
  43644 43696 43698 43703 43710 43713 43741 43756 43763 43766 43867 43881 44005 44008 44013 64286 64434 65024
  65043 65056 65106 65109 65279 65287 65294 65306 65342 65344 65392 65438 65507 65529 66045 66272 66422 67456
  67463 67506 68097 68101 68108 68152 68159 68325 68900 68942 68969 68975 69291 69317 69370 69446 69506 69633
  69688 69744 69747 69759 69811 69817 69821 69826 69837 69888 69927 69933 70003 70016 70070 70089 70095 70191
  70196 70198 70206 70209 70367 70371 70400 70459 70464 70502 70512 70587 70606 70608 70610 70625 70712 70722
  70726 70750 70835 70842 70847 70850 71090 71100 71103 71132 71219 71229 71231 71339 71341 71344 71351 71453
  71455 71458 71463 71727 71737 71995 71998 72003 72148 72154 72160 72193 72243 72251 72263 72273 72281 72330
  72344 72544 72546 72550 72752 72760 72767 72850 72874 72882 72885 73009 73018 73020 73023 73031 73104 73109
  73111 73177 73459 73472 73526 73536 73538 73562 78896 78919 90398 90413 92912 92976 92992 93504 93547 94031
  94095 94176 94179 94194 110576 110581 110589 113821 113824 118528 118576 119143 119155 119173 119210 119362
  121344 121403 121461 121476 121499 121505 122880 122888 122907 122915 122918 122928 123023 123184 123566
  123628 124139 124398 124643 124646 124654 124661 124671 125136 125252 127995 917505 917536 917760
)
EMOJI_CASE_IGNORABLE_ENDS=(
  39 46 58 94 96 168 173 175 180 184 879 885 890 901 903 1161 1369 1375 1469 1471 1474 1477 1479 1524 1541 1562
  1564 1600 1631 1648 1757 1768 1773 1807 1809 1866 1968 2037 2042 2045 2093 2139 2184 2193 2207 2306 2362 2364
  2376 2381 2391 2403 2417 2433 2492 2500 2509 2531 2558 2562 2620 2626 2632 2637 2641 2673 2677 2690 2748 2757
  2760 2765 2787 2815 2817 2876 2879 2884 2893 2902 2915 2946 3008 3021 3072 3076 3132 3136 3144 3149 3158 3171
  3201 3260 3263 3270 3277 3299 3329 3388 3396 3405 3427 3457 3530 3540 3542 3633 3642 3662 3761 3772 3782 3790
  3865 3893 3895 3897 3966 3972 3975 3991 4028 4038 4144 4151 4154 4158 4185 4192 4212 4226 4230 4237 4253 4348
  4959 5908 5939 5971 6003 6069 6077 6086 6099 6103 6109 6159 6211 6278 6313 6434 6440 6450 6459 6680 6683 6742
  6750 6752 6754 6764 6780 6783 6823 6877 6891 6915 6964 6970 6972 6978 7027 7041 7077 7081 7085 7142 7145 7149
  7153 7219 7223 7293 7378 7392 7400 7405 7412 7417 7530 7544 7679 8125 8129 8143 8159 8175 8190 8207 8217 8228
  8231 8238 8292 8303 8305 8319 8348 8432 11389 11505 11631 11647 11775 11823 12293 12333 12341 12347 12446
  12542 40981 42237 42508 42610 42621 42623 42655 42737 42785 42864 42890 42996 43001 43010 43014 43019 43046
  43052 43205 43249 43263 43309 43345 43394 43443 43449 43453 43471 43494 43566 43570 43574 43587 43596 43632
  43644 43696 43700 43704 43711 43713 43741 43757 43764 43766 43871 43883 44005 44008 44013 64286 64450 65039
  65043 65071 65106 65109 65279 65287 65294 65306 65342 65344 65392 65439 65507 65531 66045 66272 66426 67461
  67504 67514 68099 68102 68111 68154 68159 68326 68903 68942 68973 68975 69292 69317 69375 69456 69509 69633
  69702 69744 69748 69761 69814 69818 69821 69826 69837 69890 69931 69940 70003 70017 70078 70092 70095 70193
  70196 70199 70206 70209 70367 70378 70401 70460 70464 70508 70516 70592 70606 70608 70610 70626 70719 70724
  70726 70750 70840 70842 70848 70851 71093 71101 71104 71133 71226 71229 71232 71339 71341 71349 71351 71453
  71455 71461 71467 71735 71738 71996 71998 72003 72151 72155 72160 72202 72248 72254 72263 72278 72283 72342
  72345 72544 72548 72550 72758 72765 72767 72871 72880 72883 72886 73014 73018 73021 73029 73031 73105 73109
  73111 73177 73460 73473 73530 73536 73538 73562 78912 78933 90409 90415 92916 92982 92995 93506 93548 94031
  94111 94177 94180 94195 110579 110587 110590 113822 113827 118573 118598 119145 119170 119179 119213 119364
  121398 121452 121461 121476 121503 121519 122886 122904 122913 122916 122922 122989 123023 123197 123566
  123631 124143 124399 124643 124646 124655 124661 124671 125142 125259 127999 917505 917631 917999
)

EMOJI_CONTROL_STARTS=(
  0 127 173 1564 6158 8203 8206 8232 8288 65279 65520 78896 113824 119155 917504 917632 918000
)
EMOJI_CONTROL_ENDS=(
  31 159 173 1564 6158 8203 8207 8238 8303 65279 65531 78911 113827 119162 917535 917759 921599
)

EMOJI_SPACING_MARK_STARTS=(
  2307 2363 2366 2377 2382 2434 2495 2503 2507 2563 2622 2691 2750 2761 2763 2818 2880 2887 2891 3007 3009 3014
  3018 3073 3137 3202 3262 3265 3267 3315 3330 3391 3398 3402 3458 3536 3544 3570 3635 3763 3902 3967 4145 4155
  4182 4228 6070 6078 6087 6435 6441 6448 6451 6681 6741 6743 6765 6916 6974 7042 7073 7078 7143 7146 7150 7204
  7220 7393 7415 43043 43047 43136 43188 43346 43395 43444 43450 43454 43567 43571 43597 43755 43758 43765 44003
  44006 44009 44012 69632 69634 69762 69808 69815 69932 69957 70018 70067 70079 70094 70188 70194 70368 70402
  70463 70465 70471 70475 70498 70585 70602 70604 70709 70720 70725 70833 70841 70843 70846 70849 71088 71096
  71102 71216 71227 71230 71340 71342 71454 71462 71724 71736 71985 71991 72000 72002 72145 72156 72164 72249
  72279 72343 72545 72549 72551 72751 72766 72873 72881 72884 73098 73107 73110 73461 73475 73524 73534 90410
  94033
)
EMOJI_SPACING_MARK_ENDS=(
  2307 2363 2368 2380 2383 2435 2496 2504 2508 2563 2624 2691 2752 2761 2764 2819 2880 2888 2892 3007 3010 3016
  3020 3075 3140 3203 3262 3265 3268 3315 3331 3392 3400 3404 3459 3537 3550 3571 3635 3763 3903 3967 4145 4156
  4183 4228 6070 6085 6088 6438 6443 6449 6456 6682 6741 6743 6770 6916 6977 7042 7073 7079 7143 7148 7150 7211
  7221 7393 7415 43044 43047 43137 43203 43346 43395 43445 43451 43455 43568 43572 43597 43755 43759 43765 44004
  44007 44010 44012 69632 69634 69762 69810 69816 69932 69958 70018 70069 70079 70094 70190 70195 70370 70403
  70463 70468 70472 70476 70499 70586 70602 70605 70711 70721 70725 70834 70841 70844 70846 70849 71089 71099
  71102 71218 71228 71230 71340 71343 71454 71462 71726 71736 71989 71992 72000 72002 72147 72159 72164 72249
  72280 72343 72545 72549 72551 72751 72766 72873 72881 72884 73102 73108 73110 73462 73475 73525 73535 90412
  94087
)

EMOJI_PREPEND_STARTS=(
  1536 1757 1807 2192 2274 3406 69821 69837 70082 70609 71999 72001 72324 73030 73474
)
EMOJI_PREPEND_ENDS=(
  1541 1757 1807 2193 2274 3406 69821 69837 70083 70609 71999 72001 72329 73030 73474
)
