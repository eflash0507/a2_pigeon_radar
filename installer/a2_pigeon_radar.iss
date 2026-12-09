; Required inputs are supplied by tools/build_installer.ps1.
#ifndef StageDir
  #error StageDir is required
#endif
#ifndef OutputDir
  #error OutputDir is required
#endif
#ifndef AppVersion
  #error AppVersion is required
#endif
#ifndef VcRedistPath
  #error VcRedistPath is required
#endif
#ifndef VcMinVersion
  #error VcMinVersion is required
#endif

[Setup]
AppId={{7D760CFB-3C01-4C5B-BE2F-B0186403F507}
AppName=A2 pigeon radar
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}
AppPublisher=Eflash Solution
DefaultDirName={autopf}\A2 pigeon radar
UsePreviousAppDir=yes
DefaultGroupName=A2 pigeon radar
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=A2_pigeon_radar_Setup_{#AppVersion}_x64
SetupIconFile=..\windows\runner\resources\app_icon.ico
UninstallDisplayIcon={app}\a2_pigeon_radar.exe
UninstallDisplayName=A2 pigeon radar
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupLogging=yes
CloseApplications=yes
RestartApplications=no
AlwaysRestart=no
RestartIfNeededByRun=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#VcRedistPath}"; DestName: "vc_redist.x64.exe"; Flags: dontcopy

[Icons]
Name: "{autoprograms}\A2 pigeon radar"; Filename: "{app}\a2_pigeon_radar.exe"; WorkingDir: "{app}"; IconFilename: "{app}\a2_pigeon_radar.exe"

[Run]
Filename: "{app}\a2_pigeon_radar.exe"; Description: "{cm:LaunchRadar}"; WorkingDir: "{app}"; Flags: postinstall nowait skipifsilent runasoriginaluser unchecked; Check: CanLaunchRadar

; There is intentionally no Npcap payload, download, install or uninstall action.
; The shared Visual C++ runtime is also never removed by this uninstaller.
[CustomMessages]
french.LaunchRadar=Lancer A2 pigeon radar
english.LaunchRadar=Launch A2 pigeon radar
french.PrereqTitle=Vérifier Npcap
english.PrereqTitle=Check Npcap
french.PrereqDescription=L'application est installée. Vérifiez le prérequis de capture avant de la lancer.
english.PrereqDescription=The application is installed. Check its capture prerequisite before launching it.
french.Checking=Vérification des prérequis, sans démarrer de capture…
english.Checking=Checking prerequisites without starting a capture…
french.NpcapMissing=Npcap est absent ou inutilisable. Ouvrez la page officielle, téléchargez puis installez Npcap vous-même. Revenez ensuite ici et cliquez sur « Revérifier ». L'installation de l'application peut être terminée maintenant, mais la capture n'est pas prête.
english.NpcapMissing=Npcap is missing or unusable. Open the official page, download and install Npcap yourself, then return here and click Recheck. You can finish installing the application now, but capture is not ready.
french.NpcapDenied=L'accès à Npcap a été refusé pour votre compte. Ses réglages n'ont pas été modifiés. Vérifiez les autorisations avec votre administrateur, puis revérifiez. La capture n'est pas prête.
english.NpcapDenied=Npcap access was denied for your account. Its settings were not changed. Check permissions with your administrator, then recheck. Capture is not ready.
french.RuntimeInvalid=Le contrôle du Python privé ou du backend a échoué. Réparez l'application en relançant cet installateur. Le lancement automatique est désactivé ; aucune capture n'a été démarrée.
english.RuntimeInvalid=The private Python runtime or backend check failed. Repair the application by running this installer again. Automatic launch is disabled; no capture was started.
french.PrereqReady=Le runtime et l'énumération des interfaces Npcap sont disponibles. Aucun paquet n'a été capturé : l'accès effectif à la capture sera vérifié par l'application lorsque vous cliquerez sur Démarrer.
english.PrereqReady=The runtime and Npcap interface enumeration are available. No packets were captured: the application will check actual capture access when you click Start.
french.OpenNpcap=Ouvrir le site Npcap
english.OpenNpcap=Open Npcap website
french.Recheck=Revérifier
english.Recheck=Recheck
french.BrowserFailed=Impossible d'ouvrir le navigateur. Adresse officielle : https://npcap.com/#download
english.BrowserFailed=Unable to open the browser. Official address: https://npcap.com/#download
french.NotReadyFinished=L'application est installée, mais ses prérequis de capture ne sont pas prêts. Vous pourrez relancer cet installateur pour les revérifier. Npcap et Visual C++ restent des composants partagés.
english.NotReadyFinished=The application is installed, but its capture prerequisites are not ready. You can run this installer again to recheck them. Npcap and Visual C++ remain shared components.
french.OriginalUserElevated=Pour lancer l'application sans droits administrateur, fermez cet installateur puis utilisez le raccourci A2 pigeon radar du menu Démarrer.
english.OriginalUserElevated=To launch the application without administrator privileges, close this installer and use the A2 pigeon radar Start menu shortcut.
french.VcInstalling=Installation du runtime Microsoft Visual C++ x64…
english.VcInstalling=Installing the Microsoft Visual C++ x64 runtime…
french.VcFailed=Le runtime Microsoft Visual C++ x64 n'a pas pu être installé. Code : %1. L'installation de l'application est arrêtée ; relancez-la après avoir corrigé ce prérequis.
english.VcFailed=The Microsoft Visual C++ x64 runtime could not be installed. Code: %1. Application installation is stopped; retry after resolving this prerequisite.
french.VcVersionInvalid=La version minimale Visual C++ définie dans cet installateur est invalide.
english.VcVersionInvalid=The minimum Visual C++ version configured in this installer is invalid.
french.RestartRequired=Microsoft Visual C++ demande un redémarrage de Windows. Redémarrez quand vous le souhaitez avant d'utiliser l'application. Aucun redémarrage n'est effectué par cet installateur.
english.RestartRequired=Microsoft Visual C++ requires Windows to restart. Restart at your convenience before using the application. This installer will not restart Windows.

[Code]
const
  VcRuntimeKey = 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64';

var
  PrereqPage: TWizardPage;
  PrereqText: TNewStaticText;
  DownloadButton, RecheckButton: TNewButton;
  PrereqReady, OriginalUserNotElevated, VcRestartRequired, ProbeBusy: Boolean;
  LastProbeCode: Integer;

function ReadVcVersion(RootKey: Integer; var Version: Int64): Boolean;
var
  Installed: Cardinal;
  Text: String;
begin
  Result := False;
  if not RegQueryDWordValue(RootKey, VcRuntimeKey, 'Installed', Installed) then
    Exit;
  if Installed <> 1 then
    Exit;
  if not RegQueryStringValue(RootKey, VcRuntimeKey, 'Version', Text) then
    Exit;
  if (Length(Text) > 0) and ((Text[1] = 'v') or (Text[1] = 'V')) then
    Delete(Text, 1, 1);
  Result := StrToVersion(Text, Version);
end;

function VcReady: Boolean;
var
  Required, Installed: Int64;
begin
  Result := False;
  if not StrToVersion('{#VcMinVersion}', Required) then
    Exit;
  { Both registry views use the explicit x64 subkey, never the x86 runtime. }
  if ReadVcVersion(HKLM64, Installed) then
    if ComparePackedVersion(Installed, Required) >= 0 then begin
      Result := True;
      Exit;
    end;
  if ReadVcVersion(HKLM32, Installed) then
    Result := ComparePackedVersion(Installed, Required) >= 0;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Required: Int64;
  ExitCode: Integer;
begin
  Result := '';
  if not StrToVersion('{#VcMinVersion}', Required) then begin
    Result := CustomMessage('VcVersionInvalid');
    Exit;
  end;
  if VcReady then
    Exit;
  WizardForm.StatusLabel.Caption := CustomMessage('VcInstalling');
  ExtractTemporaryFile('vc_redist.x64.exe');
  if not Exec(ExpandConstant('{tmp}\vc_redist.x64.exe'),
    '/install /quiet /norestart', '', SW_HIDE, ewWaitUntilTerminated, ExitCode) then begin
    Result := FmtMessage(CustomMessage('VcFailed'), [IntToStr(ExitCode)]);
    Exit;
  end;
  if ExitCode = 3010 then
    VcRestartRequired := True;
  { 1638 can mean another/newer runtime appeared while Setup was running. }
  if ((ExitCode <> 0) and (ExitCode <> 3010) and (ExitCode <> 1638)) or not VcReady then
    Result := FmtMessage(CustomMessage('VcFailed'), [IntToStr(ExitCode)]);
end;

function CanLaunchRadar: Boolean;
begin
  Result := PrereqReady and OriginalUserNotElevated and not VcRestartRequired;
end;

procedure UpdatePrereqText;
begin
  case LastProbeCode of
    0: PrereqText.Caption := CustomMessage('PrereqReady');
    11: PrereqText.Caption := CustomMessage('NpcapDenied');
    12: PrereqText.Caption := CustomMessage('RuntimeInvalid');
  else
    PrereqText.Caption := CustomMessage('NpcapMissing');
  end;
  if VcRestartRequired then
    PrereqText.Caption := PrereqText.Caption + #13#10#13#10 + CustomMessage('RestartRequired');
  if PrereqReady and not OriginalUserNotElevated then
    PrereqText.Caption := PrereqText.Caption + #13#10#13#10 + CustomMessage('OriginalUserElevated');
  DownloadButton.Enabled := (LastProbeCode = 10) and not ProbeBusy;
end;

procedure RunPrerequisiteCheck;
var
  Python, Params: String;
  ExitCode: Integer;
begin
  if ProbeBusy then
    Exit;
  ProbeBusy := True;
  PrereqReady := False;
  OriginalUserNotElevated := False;
  LastProbeCode := 12;
  RecheckButton.Enabled := False;
  DownloadButton.Enabled := False;
  PrereqText.Caption := CustomMessage('Checking');
  WizardForm.NextButton.Enabled := False;
  try
    Python := ExpandConstant('{app}\runtime\python\python.exe');
    Params := '-I -B -X utf8 "' + ExpandConstant('{app}\installer\check_prerequisites.py') +
      '" --app-dir "' + ExpandConstant('{app}') + '"';
    try
      if ExecAsOriginalUser(Python, Params, ExpandConstant('{app}'), SW_HIDE,
        ewWaitUntilTerminated, ExitCode) then begin
        if (ExitCode = 0) or (ExitCode = 10) or (ExitCode = 11) or (ExitCode = 12) then
          LastProbeCode := ExitCode;
      end;
      PrereqReady := LastProbeCode = 0;
      if PrereqReady then begin
        { runasoriginaluser alone is not enough if Setup was already elevated. }
        Params := '-I -B -c "import ctypes,sys;sys.exit(1 if ctypes.windll.shell32.IsUserAnAdmin() else 0)"';
        if ExecAsOriginalUser(Python, Params, ExpandConstant('{app}'), SW_HIDE,
          ewWaitUntilTerminated, ExitCode) then
          OriginalUserNotElevated := ExitCode = 0;
      end;
    except
      LastProbeCode := 12;
      PrereqReady := False;
      OriginalUserNotElevated := False;
    end;
  finally
    ProbeBusy := False;
    RecheckButton.Enabled := True;
    WizardForm.NextButton.Enabled := True;
    UpdatePrereqText;
    Log('Prerequisite check exit code: ' + IntToStr(LastProbeCode));
  end;
end;

procedure RecheckClick(Sender: TObject);
begin
  RunPrerequisiteCheck;
end;

procedure DownloadClick(Sender: TObject);
var
  ErrorCode: Integer;
begin
  try
    if ShellExecAsOriginalUser('open', 'https://npcap.com/#download', '', '',
      SW_SHOWNORMAL, ewNoWait, ErrorCode) then
      Exit;
  except
    { Leave the exact public URL visible instead of falling back to elevation. }
  end;
  MsgBox(CustomMessage('BrowserFailed'), mbInformation, MB_OK);
end;

procedure InitializeWizard;
begin
  LastProbeCode := 12;
  PrereqPage := CreateCustomPage(wpInstalling, CustomMessage('PrereqTitle'),
    CustomMessage('PrereqDescription'));
  PrereqText := TNewStaticText.Create(PrereqPage);
  PrereqText.Parent := PrereqPage.Surface;
  PrereqText.Left := 0;
  PrereqText.Top := 0;
  PrereqText.Width := PrereqPage.SurfaceWidth;
  PrereqText.Height := ScaleY(160);
  PrereqText.AutoSize := False;
  PrereqText.WordWrap := True;
  DownloadButton := TNewButton.Create(PrereqPage);
  DownloadButton.Parent := PrereqPage.Surface;
  DownloadButton.Left := 0;
  DownloadButton.Top := ScaleY(170);
  DownloadButton.Width := ScaleX(180);
  DownloadButton.Height := ScaleY(28);
  DownloadButton.Caption := CustomMessage('OpenNpcap');
  DownloadButton.OnClick := @DownloadClick;
  RecheckButton := TNewButton.Create(PrereqPage);
  RecheckButton.Parent := PrereqPage.Surface;
  RecheckButton.Left := ScaleX(188);
  RecheckButton.Top := DownloadButton.Top;
  RecheckButton.Width := ScaleX(120);
  RecheckButton.Height := DownloadButton.Height;
  RecheckButton.Caption := CustomMessage('Recheck');
  RecheckButton.OnClick := @RecheckClick;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    RunPrerequisiteCheck;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = PrereqPage.ID) and PrereqReady and not VcRestartRequired;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = PrereqPage.ID then begin
    WizardForm.BackButton.Visible := False;
    UpdatePrereqText;
  end;
  if CurPageID = wpFinished then begin
    if not PrereqReady then
      WizardForm.FinishedLabel.Caption := CustomMessage('NotReadyFinished')
    else
      WizardForm.FinishedLabel.Caption := CustomMessage('PrereqReady');
    if VcRestartRequired then
      WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('RestartRequired')
    else if PrereqReady and not OriginalUserNotElevated then
      WizardForm.FinishedLabel.Caption := WizardForm.FinishedLabel.Caption + #13#10#13#10 + CustomMessage('OriginalUserElevated');
  end;
end;

function GetCustomSetupExitCode: Integer;
begin
  Result := 0;
  if VcRestartRequired then
    Result := 3010;
end;
