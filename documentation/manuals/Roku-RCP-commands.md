# Roku SoundBridge commands: what the app uses and what works

Report date: 18 December 2026. Unit: SoundBridge M2000, firmware 3.0.44, wired, music server DS923.

The list of 149 commands comes from the Roku itself (the `help` command on the control port, 5555). This page is rebuilt by `py/rcp_report.py` from `documentation/manuals/rcp-commands.json`.

| Column | Meaning |
|---|---|
| **In the app** | ✓ = the app sends this command somewhere (worked out from the source). Blank = not used. |
| **Works** | ✓ = works: tried on this unit, or (note says "in daily use, assumed good") used every day and changes something, so taken as working. ✗ = tried and does not work on this unit (the note says why). Blank = not tried. |

**Totals:** 149 commands. The app uses 83. Working: 82 (52 checked, 30 assumed good from daily use). Not working: 17.

## Playback and queue

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `Play` | Start or resume playback | ✓ | ✓ | in daily use, assumed good |
| `Pause` | Pause playback | ✓ | ✓ | in daily use, assumed good |
| `PlayPause` | Toggle play and pause | ✓ | ✓ | in daily use, assumed good |
| `Stop` | Stop playback | ✓ | ✓ | in daily use, assumed good |
| `Next` | Skip to the next track | ✓ | ✓ | in daily use, assumed good |
| `Previous` | Back to the previous track (or the start of this one) | ✓ | ✓ | in daily use, assumed good |
| `Shuffle` | Set shuffle on or off | ✓ | ✓ | in daily use, assumed good |
| `Repeat` | Set repeat (off, one, all) | ✓ | ✓ | in daily use, assumed good |
| `GetTransportState` | Is it playing, paused or stopped | ✓ | ✓ | Answered "Play" |
| `GetElapsedTime` | Time played so far in the track | ✓ | ✓ |  |
| `GetTotalTime` | Length of the track | ✓ | ✓ |  |
| `GetVolume` | Current volume | ✓ | ✓ | Answered 72 |
| `SetVolume` | Set the volume (0-100) | ✓ | ✓ | Set to its current value: OK |
| `GetCurrentSongInfo` | Details of the playing track (title, artist, album, genre, format, stream address) | ✓ | ✓ |  |
| `ListNowPlayingQueue` | The queue of tracks | ✓ | ✓ | Returned the 10 queued tracks |
| `GetCurrentNowPlayingIndex` | Position of the playing track in the queue | ✓ | ✓ | Gives an error when nothing is playing from the queue |
| `PlayIndex` | Play the queue entry at a position | ✓ | ✓ | in daily use, assumed good |
| `QueueAndPlay` | Replace the queue with items and play | ✓ | ✓ | in daily use, assumed good |
| `QueueAndPlayOne` | Play one item now | ✓ | ✓ | in daily use, assumed good |
| `NowPlayingClear` | Empty the queue | ✓ | ✓ | in daily use, assumed good |
| `NowPlayingRemoveAt` | Remove one entry from the queue | ✓ | ✓ | in daily use, assumed good |
| `NowPlayingInsert` | Add a track or album to the queue (play next, or at the end) |  |  | Not tested: it changes the queue while music is playing |
| `PlayStation` | Play an internet radio stream by address | ✓ | ✓ | in daily use, assumed good |
| `PlayStationWithID` | Play a station from the Roku Radio service |  |  | The Roku Radio service no longer exists |

## Presets (the 18 radio presets)

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `ListPresets` | List the 18 presets | ✓ | ✓ | Returned 18 |
| `GetPresetInfo` | Name, address and type of one preset | ✓ | ✓ |  |
| `PlayPreset` | Play a preset | ✓ | ✓ | in daily use, assumed good |
| `SetPreset` | Store the "working song" in a preset slot | ✓ | ✓ | in daily use, assumed good |
| `SetWorkingSongInfo` | Fill in the working song (title, address, format...) | ✓ | ✓ | in daily use, assumed good |
| `ClearWorkingSong` | Empty the working song | ✓ | ✓ | in daily use, assumed good |
| `GetWorkingSongInfo` | Read back the working song |  | ✓ | Answered (empty when nothing is being edited) |
| `UploadAllPresetsToRokuRadioServer` | Back up the presets to the Roku Radio service |  |  | Service no longer exists |
| `UpdateFromRokuRadioServer` | Fetch presets from the Roku Radio service |  |  | Service no longer exists |

## Music server and library browsing

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `ListServers` | List the music servers found | ✓ | ✓ | Returned 5 (DS923, a TV, the app's playlists x2, Internet Radio) |
| `ServerConnect` | Connect to a server | ✓ | ✓ | in daily use, assumed good |
| `ServerDisconnect` | Disconnect from the server | ✓ | ✓ | in daily use, assumed good |
| `GetConnectedServer` | Which server is connected | ✓ | ✓ |  |
| `GetActiveServerInfo` | Type and name of the server in use | ✓ | ✓ |  |
| `ServerGetCapabilities` | What the server can do (browse, search, playlists) | ✓ | ✓ | DS923: browse only, no query support, no playlists |
| `ServerLaunchUI` | Open the server's own menu on the Roku display |  |  |  |
| `SetServerFilter` | Limit which servers are shown |  |  |  |
| `SetServerConnectPassword` | Password for a protected server |  |  |  |
| `ListContainerContents` | List the folder you are in | ✓ | ✓ | The app's library browser; in daily use, assumed good |
| `GetCurrentContainerPath` | Where you are in the folder tree | ✓ | ✓ |  |
| `ContainerEnter` | Go into a folder | ✓ | ✓ | in daily use, assumed good |
| `ContainerExit` | Go up a folder | ✓ | ✓ | in daily use, assumed good |
| `ListSongs` | All songs |  | ✗ | Returns nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `ListAlbums` | All albums |  | ✗ | Returns nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `ListArtists` | All artists |  | ✗ | Returns nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `ListComposers` | All composers |  | ✗ | Returns nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `ListGenres` | All genres |  | ✗ | Returns nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `ListLocations` | Locations |  | ✗ | Error on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `ListMediaLanguages` | Languages of the media |  | ✗ | Error on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `ListPlaylists` | Server playlists |  | ✗ | Returns nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `ListPlaylistSongs` | Songs in a server playlist |  |  | Needs a playlist; none on DS923 |
| `SearchSongs` | Search songs |  | ✗ | Finds nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `SearchArtists` | Search artists |  | ✗ | Finds nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `SearchAlbums` | Search albums |  | ✗ | Finds nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `SearchComposers` | Search composers |  | ✗ | Finds nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `SearchAll` | Search everything |  | ✗ | Finds nothing on DS923. Retested 14 Dec 2026 against the app's own server (Roku UI playlists, with a playlist and a music folder): same, so it is not just DS923. The browse command ListContainerContents works on that server, but the server offers no search. |
| `SetBrowseFilterAlbum` | Filter lists to an album |  |  |  |
| `SetBrowseFilterArtist` | Filter lists to an artist |  |  |  |
| `SetBrowseFilterComposer` | Filter lists to a composer |  |  |  |
| `SetBrowseFilterGenre` | Filter lists to a genre |  |  |  |
| `SetBrowseFilterLocation` | Filter lists to a location |  |  |  |
| `SetBrowseFilterMediaLanguage` | Filter lists to a language |  |  |  |
| `SetBrowseFilterTopStations` | Filter to the Roku Radio top stations |  |  | Service no longer exists |
| `SetBrowseFilterFavorites` | Filter to favourites |  |  |  |
| `GetSongInfo` | Details of any song by its id |  |  | Needs a song id; not tried |
| `SetSongListSort` | Sort order of song lists |  |  |  |
| `SetBrowseListSort` | Sort order of browse lists |  |  |  |

## Display and visualizers

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `GetDisplayData` | The picture the display is showing right now (512 x 32) | ✓ | ✓ | Drives the Real VFD view |
| `GetDisplayUpdateID` | A counter that changes when the display changes | ✓ | ✓ | Counts about 30 a second, so not useful for change detection |
| `DisplayUpdateEventSubscribe` | Be told when the display changes |  | ✓ | Gave one event on subscribing, none after |
| `DisplayUpdateEventUnsubscribe` | Stop the display change events |  |  |  |
| `GetVisualizer` | Which view the Roku is on (Clock, VU meters...) | ✓ | ✓ |  |
| `SetVisualizer` | Choose the view | ✓ | ✓ | Set to its current value: OK |
| `ListVisualizers` | The views the Roku has | ✓ | ✓ | The same 6 the app lists |
| `GetVisualizerMode` | Full or partial screen view | ✓ | ✓ |  |
| `SetVisualizerMode` | Choose full or partial | ✓ | ✓ | Set to its current value: OK |
| `VisualizerMode` | Alias of the mode commands |  |  |  |
| `GetVizDataVU` | Live level (VU) values | ✓ | ✓ | in daily use, assumed good |
| `GetVizDataFreq` | Live frequency bands | ✓ | ✓ | in daily use, assumed good |
| `GetVizDataScope` | Live waveform | ✓ | ✓ | in daily use, assumed good |

## Remote control

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `IrDispatchCommand` | Press a remote key (CK_PLAY, CK_MENU...) | ✓ | ✓ | The app's remote and brightness keys; in daily use, assumed good |
| `IrDemodSubscribe` | Be sent the keys pressed on the real remote |  | ✗ | Accepted, but nothing arrived in two 40-second tests |
| `IrDemodUnsubscribe` | Stop IR events |  | ✓ |  |

## Clock and time zone

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `GetTime` | The Roku's time | ✓ | ✓ |  |
| `GetDate` | The Roku's date | ✓ | ✓ |  |
| `SetTime` | Set the time | ✓ | ✓ | in daily use, assumed good |
| `SetDate` | Set the date | ✓ | ✓ | in daily use, assumed good |
| `ListTimeZones` | The 68 time zones | ✓ | ✓ |  |
| `GetTimeZone` | The zone in use | ✓ | ✓ | London/Dublin Time |
| `SetTimeZone` | Choose the zone (by position in the list) | ✓ | ✓ | Added to the app this session; set to its current value: OK |
| `ListRegions` | Regions (country list) |  | ✓ | Returns 244 entries; not used |
| `SetRegion` | Choose the region |  |  |  |

## Network

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `GetIfConfig` | Network interface details | ✓ | ✓ |  |
| `GetLinkStatus` | Cable link up or down | ✓ | ✓ |  |
| `GetIPAddress` | The Roku's address | ✓ | ✓ |  |
| `GetMACAddress` | The Roku's hardware address | ✓ | ✓ |  |
| `ListWiFiNetworks` | Wi-Fi networks in range | ✓ | ✗ | This unit is wired: "no Wi-Fi interface" |
| `GetWiFiNetworkSelection` | The chosen Wi-Fi network | ✓ | ✓ |  |
| `SetWiFiNetworkSelection` | Choose a Wi-Fi network | ✓ |  | Not tried: this unit is wired |
| `SetWiFiPassword` | Wi-Fi password | ✓ |  | Not tried: this unit is wired |
| `GetConnectedWiFiNetwork` | The Wi-Fi network joined | ✓ | ✗ | Empty on this wired unit |
| `GetWiFiSignalQuality` | Wi-Fi signal strength | ✓ | ✗ | Error on this wired unit |

## Device, language and settings

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `GetFriendlyName` | The Roku's name | ✓ | ✓ |  |
| `SetFriendlyName` | Rename the Roku | ✓ | ✓ | Set to its current name: OK |
| `GetSoftwareVersion` | Firmware version | ✓ | ✓ | 3.0.44 |
| `GetBootMode` | Boot mode | ✓ | ✓ | Release |
| `GetOption` | Read an option (standby mode, boot mode) | ✓ | ✓ |  |
| `SetOption` | Change an option | ✓ | ✓ | Set to its current value: OK |
| `ListLanguages` | Menu languages | ✓ | ✓ |  |
| `GetLanguage` | Menu language in use | ✓ | ✓ |  |
| `SetLanguage` | Choose the menu language (by position) | ✓ | ✓ | No reply line when set to its current value; language unchanged |
| `Reboot` | Restart the Roku | ✓ | ✓ | Restart button in Roku settings (asks first); in daily use, assumed good |
| `GetUniqueId` | The Roku's unique id | ✓ | ✓ | Same as its MAC address |
| `SetUniqueId` | Change that id |  |  | Not wanted |
| `GetInitialSetupComplete` | Has first-time setup been done | ✓ | ✓ | Complete |
| `SetInitialSetupComplete` | Mark setup done |  |  |  |
| `GetRequiredSetupSteps` | Setup steps still to do | ✓ | ✓ | Language |
| `GetTermsOfServiceUrl` | Terms of service address | ✓ | ✓ | A dead address |
| `AcceptTermsOfService` | Accept the terms |  |  |  |

## Firmware and reset

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `CheckSoftwareUpgrade` | Ask the update server if there is a newer version |  |  | Roku's update server no longer exists (the app has a stand-in trial) |
| `ExecuteSoftwareUpgrade` | Download and install an update |  |  | See above |
| `ResetToFactoryDefaults` | Wipe the Roku |  |  | Deliberately not used |

## Protocol housekeeping

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `help` | List all the commands |  | ✓ | Where this list comes from |
| `exit` | Close the connection |  |  |  |
| `CancelTransaction` | Cancel a running list command |  |  |  |
| `GetListResultType` | How lists are returned | ✓ | ✓ | full |
| `SetListResultType` | Change how lists are returned |  |  |  |
| `GetListResult` | Fetch part of a list |  |  |  |
| `GetDataResultType` | How data is returned | ✓ |  |  |
| `SetDataResultType` | Change how data is returned |  |  |  |
| `GetProgressMode` | Progress messages on or off | ✓ | ✓ | off |
| `SetProgressMode` | Switch progress messages |  |  |  |
| `DeleteList` | Free a stored list |  |  |  |

## Raw network sockets and UPnP

| Command | What it does | In the app | Works | Notes |
|---|---|:-:|:-:|---|
| `SocketDatagramOpen` | Open a UDP socket from the Roku |  |  |  |
| `SocketStreamOpen` | Open a TCP connection from the Roku |  |  |  |
| `SocketStreamListenerOpen` | Listen for TCP connections on the Roku |  |  |  |
| `SocketStreamSpawn` | Accept a connection |  |  |  |
| `SocketClose` | Close a socket |  |  |  |
| `SocketReceiveBytes` | Read from a socket |  |  |  |
| `SocketSendBytes` | Write to a socket |  |  |  |
| `SocketEventSubscribe` | Be told about socket activity |  |  |  |
| `SocketEventUnsubscribe` | Stop socket events |  |  |  |
| `UPnPSearch` | Look for UPnP devices from the Roku |  |  |  |
| `UPnPGetDeviceInfo` | Details of a UPnP device |  |  |  |
| `UPnPGetDeviceDescription` | Description of a UPnP device |  |  |  |

## Also used by the app, but not commands the Roku lists

| Command | What it is |
|---|---|
| `GetPowerState` | On or standby. The Roku answers it ("on") but leaves it out of its help list. |
| `Reconnect, Hangup` | The app's own words for dropping and reopening its connection. They never go to the Roku. |
