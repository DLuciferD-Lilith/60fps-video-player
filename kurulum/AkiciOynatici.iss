; Akıcı Oynatıcı kurulum betiği (Inno Setup 6, ücretsiz: https://jrsoftware.org/isinfo.php)
; Önce dağıtım klasörü hazırlanır:  runtime\vs\python.exe araclar\dagitim_hazirla.py
; Sonra derlenir:                   "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" kurulum\AkiciOynatici.iss
; Çıktı: dist\60FPS-Video-Player-Setup.exe

; Programın adı dile göre değişir: [CustomMessages] ProgramAdi
#define Surum "1.0.0"
#define Exe "AkiciOynatici.exe"
#define ProgId "AkiciOynatici.Video"

[Setup]
AppId={{A0AD6585-0E2A-453F-BEA3-4291A0A2B592}
AppName={cm:ProgramAdi}
AppVersion={#Surum}
AppPublisher=DLuciferD
; Varsayılan yol Türkçe karaktersiz (kullanıcı değiştirirse de çalışır: başlatıcı UTF-8 kod sayfası kullanıyor)
DefaultDirName={autopf}\AkiciOynatici
DefaultGroupName={cm:ProgramAdi}
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={cm:ProgramAdi}
SetupIconFile=..\ui\uygulama_ikonu.ico
OutputDir=..\dist
OutputBaseFilename=60FPS-Video-Player-Setup
Compression=lzma2/ultra64
SolidCompression=yes
LZMANumBlockThreads=4
; sıkıştırma ayrı (64 bit) süreçte: derleyicinin kendi belleği ultra64 sözlüğe yetmiyordu ("Out of memory")
LZMAUseSeparateProcess=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern
; Yönetici değilse kullanıcının kendi klasörüne kurabilsin
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ChangesAssociations=yes
DisableProgramGroupPage=yes

; Sihirbaz dili seçilerek başlar (Windows diline uyan seçili gelir)
ShowLanguageDialog=yes

[Languages]
Name: "tr"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
tr.ProgramAdi=Akıcı Oynatıcı
en.ProgramAdi=60 FPS Video Player
tr.Masaustu=Masaüstüne kısayol oluştur
en.Masaustu=Create a desktop shortcut
tr.EkKisayollar=Ek kısayollar:
en.EkKisayollar=Additional shortcuts:
tr.BirlikteAc=Video dosyalarında "Birlikte aç" listesine ekle
en.BirlikteAc=Add to the "Open with" list for video files
tr.Iliskiler=Dosya ilişkileri:
en.Iliskiler=File associations:
tr.Baslat=%1 uygulamasını başlat
en.Baslat=Launch %1
tr.AyarSil=Ayarlarınız ve hazırlanmış yapay zekâ motorları da silinsin mi?%n(Yeniden kurarsanız motorlar ilk açılışta tekrar hazırlanır.)
en.AyarSil=Also delete your settings and the prepared AI engines?%n(If you reinstall, the engines are prepared again on first launch.)

[Tasks]
Name: "masaustu"; Description: "{cm:Masaustu}"; GroupDescription: "{cm:EkKisayollar}"
Name: "birlikteac"; Description: "{cm:BirlikteAc}"; GroupDescription: "{cm:Iliskiler}"

[Files]
Source: "..\dist\AkiciOynatici\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Dil değiştirilerek yeniden kurulunca öbür dildeki eski kısayol kalmasın
Type: files; Name: "{autoprograms}\Akıcı Oynatıcı.lnk"
Type: files; Name: "{autoprograms}\60 FPS Video Player.lnk"
Type: files; Name: "{autodesktop}\Akıcı Oynatıcı.lnk"
Type: files; Name: "{autodesktop}\60 FPS Video Player.lnk"

[UninstallDelete]
Type: files; Name: "{app}\kurulum_dili.txt"

[Icons]
Name: "{autoprograms}\{cm:ProgramAdi}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{cm:ProgramAdi}"; Filename: "{app}\{#Exe}"; Tasks: masaustu

[Registry]
; "Birlikte aç" (varsayılan oynatıcıyı değiştirmez; kullanıcı isterse kendisi seçer)
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueData: "Video ({cm:ProgramAdi})"; Flags: uninsdeletekey; Tasks: birlikteac
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueData: "{app}\{#Exe},0"; Tasks: birlikteac
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueData: """{app}\{#Exe}"" ""%1"""; Tasks: birlikteac
Root: HKA; Subkey: "Software\Classes\Applications\{#Exe}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{cm:ProgramAdi}"; Flags: uninsdeletekey; Tasks: birlikteac
Root: HKA; Subkey: "Software\Classes\Applications\{#Exe}\shell\open\command"; ValueType: string; ValueData: """{app}\{#Exe}"" ""%1"""; Tasks: birlikteac
#define Uzanti(U) \
  'Root: HKA; Subkey: "Software\Classes\' + U + '\OpenWithProgids"; ValueType: string; ValueName: "' + ProgId + '"; ValueData: ""; Flags: uninsdeletevalue; Tasks: birlikteac' + NewLine + \
  'Root: HKA; Subkey: "Software\Classes\Applications\' + Exe + '\SupportedTypes"; ValueType: string; ValueName: "' + U + '"; ValueData: ""; Tasks: birlikteac' + NewLine
#emit Uzanti(".mkv")
#emit Uzanti(".mp4")
#emit Uzanti(".avi")
#emit Uzanti(".mov")
#emit Uzanti(".webm")
#emit Uzanti(".m2ts")
#emit Uzanti(".ts")
#emit Uzanti(".wmv")
#emit Uzanti(".m4v")

[Run]
Filename: "{app}\{#Exe}"; Description: "{cm:Baslat,{cm:ProgramAdi}}"; Flags: nowait postinstall skipifsilent

[Code]
// Sihirbazda seçilen dil programa da geçsin (dil.py okur)
procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    SaveStringToFile(ExpandConstant('{app}\kurulum_dili.txt'), ActiveLanguage, False);
end;

// Kaldırırken: ayarlar ve TensorRT motor önbelleği (%LOCALAPPDATA%\AkiciOynatici) de silinsin mi?
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Klasor: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Klasor := ExpandConstant('{localappdata}\AkiciOynatici');
    if DirExists(Klasor) and (not UninstallSilent) and
       (MsgBox(CustomMessage('AyarSil'), mbConfirmation, MB_YESNO) = IDYES) then
      DelTree(Klasor, True, True, True);
  end;
end;
