; Instalador de V+ IDLE (Inno Setup 6). Lo arma empaquetado\construir.ps1:
;
;   ISCC.exe /DAppVersion=0.2.0 empaquetado\instalador.iss
;
; Antes hay que armar dist\vplus-idle con PyInstaller (vplus-idle.spec).
; No instala ACE: la DLL de Omron (Ace.Communication.dll) viene con Omron ACE y no se
; puede redistribuir. Sin ACE la consola funciona en modo simulador.

#define AppName "V+ IDLE"
#define AppExe "vplus-idle.exe"
; El comando para la terminal (como un compilador): la carpeta del programa se agrega
; al PATH y ahí queda una copia del ejecutable con este nombre.
#define AppComando "aceidle"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F1C3A52-9D4E-4B7A-8C21-5E0A7D3B9F14}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Proyecto omron-vpp-idle
AppComments=Consola interactiva para robots Omron eV+
; Por usuario: no pide permisos de administrador (sirve en las PCs del laboratorio).
; Queda en %LOCALAPPDATA%\Programs\V+ IDLE. Quien tenga permisos puede elegir "para todos".
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=VPlusIDLE-Setup-{#AppVersion}
SetupIconFile=vplus-idle.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; Avisa a Windows que cambió el PATH (las terminales que se abran después lo ven)
ChangesEnvironment=yes
; Una actualización con la consola abierta: el instalador la cierra (Restart Manager)
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "path"; Description: "Agregar el comando {#AppComando} a la terminal (PATH)"
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"; Flags: unchecked

[Files]
Source: "..\dist\vplus-idle\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\ejemplos\*.v2"; DestDir: "{app}\ejemplos"; Flags: ignoreversion
; El mismo ejecutable con el nombre del comando: busca _internal\ en su carpeta, así que
; una copia funciona igual (vplus-idle también queda en el PATH).
Source: "..\dist\vplus-idle\{#AppExe}"; DestDir: "{app}"; DestName: "{#AppComando}.exe"; Flags: ignoreversion

[Icons]
; Con Windows Terminal (si está instalado) la consola se ve mejor: colores y Unicode completos.
Name: "{autoprograms}\{#AppName}"; Filename: "{code:Lanzador}"; Parameters: "{code:Argumentos|}"; \
  WorkingDir: "{app}"; IconFilename: "{app}\{#AppExe}"; Comment: "Consola V+ (simulador)"
Name: "{autoprograms}\{#AppName} - emulador de ACE"; Filename: "{code:Lanzador}"; \
  Parameters: "{code:Argumentos|--ace}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExe}"; \
  Comment: "Abre la consola y se conecta al emulador de ACE"
Name: "{autodesktop}\{#AppName}"; Filename: "{code:Lanzador}"; Parameters: "{code:Argumentos|}"; \
  WorkingDir: "{app}"; IconFilename: "{app}\{#AppExe}"; Tasks: escritorio

[Run]
Filename: "{code:Lanzador}"; Parameters: "{code:Argumentos|}"; WorkingDir: "{app}"; \
  Description: "Abrir {#AppName}"; Flags: postinstall nowait skipifsilent
; /actualizar abre el instalador en silencio con /RELANZAR=1: al terminar, vuelve a abrir la consola
Filename: "{code:Lanzador}"; Parameters: "{code:Argumentos|}"; WorkingDir: "{app}"; \
  Flags: nowait; Check: Relanzar

[Code]
const
  DllAceRelativa = 'bin\Modules\Ace\Ace.Communication.dll';

function WindowsTerminal: String;
begin
  Result := ExpandConstant('{localappdata}\Microsoft\WindowsApps\wt.exe');
  if not FileExists(Result) then
    Result := '';
end;

{ Qué abre el acceso directo: Windows Terminal con la consola adentro, o la consola sola. }
function Lanzador(Param: String): String;
begin
  Result := WindowsTerminal;
  if Result = '' then
    Result := ExpandConstant('{app}\{#AppExe}');
end;

function Argumentos(Param: String): String;
begin
  if WindowsTerminal <> '' then
    Result := '--title "{#AppName}" -d "' + ExpandConstant('{app}') + '" "' +
              ExpandConstant('{app}\{#AppExe}') + '" ' + Param
  else
    Result := Param;
end;

{ La actualización desde la consola (/actualizar) pasa /RELANZAR=1. }
function Relanzar: Boolean;
begin
  Result := ExpandConstant('{param:RELANZAR|0}') = '1';
end;

{ --- PATH: el del usuario, o el del sistema si se instaló para todos --------- }
function RaizPath: Integer;
begin
  if IsAdminInstallMode then Result := HKEY_LOCAL_MACHINE else Result := HKEY_CURRENT_USER;
end;

function ClavePath: String;
begin
  if IsAdminInstallMode then
    Result := 'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'
  else
    Result := 'Environment';
end;

function EnElPath(Path, Carpeta: String): Boolean;
begin
  Result := Pos(';' + Uppercase(Carpeta) + ';', ';' + Uppercase(Path) + ';') > 0;
end;

procedure AgregarAlPath;
var
  Path, Carpeta: String;
begin
  Carpeta := ExpandConstant('{app}');
  if not RegQueryStringValue(RaizPath, ClavePath, 'Path', Path) then
    Path := '';
  if EnElPath(Path, Carpeta) then
    Exit;
  if (Path <> '') and (Path[Length(Path)] <> ';') then
    Path := Path + ';';
  RegWriteExpandStringValue(RaizPath, ClavePath, 'Path', Path + Carpeta);
end;

procedure QuitarDelPath;
var
  Path, Carpeta: String;
begin
  Carpeta := ExpandConstant('{app}');
  if not RegQueryStringValue(RaizPath, ClavePath, 'Path', Path) then
    Exit;
  if not EnElPath(Path, Carpeta) then
    Exit;
  Path := ';' + Path + ';';
  StringChangeEx(Path, ';' + Carpeta + ';', ';', True);
  while Pos(';;', Path) > 0 do
    StringChangeEx(Path, ';;', ';', True);
  if (Length(Path) > 0) and (Path[1] = ';') then
    Delete(Path, 1, 1);
  if (Length(Path) > 0) and (Path[Length(Path)] = ';') then
    Delete(Path, Length(Path), 1);
  RegWriteExpandStringValue(RaizPath, ClavePath, 'Path', Path);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('path') then
    AgregarAlPath;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    QuitarDelPath;
end;

function AceEnProgramFiles(ProgramFiles: String): Boolean;
var
  FindRec: TFindRec;
  Omron: String;
begin
  Result := False;
  Omron := AddBackslash(ProgramFiles) + 'OMRON';
  if not FindFirst(Omron + '\ACE*', FindRec) then
    Exit;
  try
    repeat
      if ((FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0) and
         (FindRec.Name <> '.') and (FindRec.Name <> '..') and
         FileExists(Omron + '\' + FindRec.Name + '\' + DllAceRelativa) then
      begin
        Result := True;
        Exit;
      end;
    until not FindNext(FindRec);
  finally
    FindClose(FindRec);
  end;
end;

function AceInstalado: Boolean;
begin
  Result := AceEnProgramFiles(ExpandConstant('{commonpf64}')) or
            AceEnProgramFiles(ExpandConstant('{commonpf32}'));
end;

{ ACE no es obligatorio (el simulador funciona sin él), pero sin ACE no se puede
  conectar al emulador ni a un robot: se avisa antes de instalar. }
function InitializeSetup: Boolean;
begin
  Result := True;
  if not AceInstalado then
    Result := MsgBox('No encontré Omron ACE en esta PC.' + #13#10#13#10 +
      'V+ IDLE va a funcionar en modo simulador, pero para conectarse al emulador ' +
      'de ACE o a un robot real hace falta instalar Omron ACE (4.7 o superior).' + #13#10 +
      '(Si ACE está en otra carpeta, se puede indicar con la variable de entorno ACE_BIN.)' + #13#10#13#10 +
      '¿Instalar V+ IDLE de todas formas?',
      mbConfirmation, MB_YESNO) = IDYES;
end;
