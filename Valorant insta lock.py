#!/usr/bin/env python3
"""
Valorant Match Assistant
========================
A Python tool to interact with your Valorant match data using the local client API.

Features:
- Auto-detect region
- View all player names in pre-game and current game
- See which side (attackers/defenders) you'll be on
- Instalock any agent
- Dodge Checker - analyze teammates

Requirements:
- Valorant must be running on your PC
- pip install requests

DISCLAIMER: Use responsibly. Instalocking is against Riot's Terms of Service
and may result in a ban. This tool is for educational purposes.
"""

import requests
import base64
import json
import os
import time
import sys
import re
from typing import Optional, Dict, Any, List
from pathlib import Path

# Disable SSL warnings for local API
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class ValorantClient:
    """Client for interacting with Valorant's local and remote APIs."""
    
    # Agent UUIDs mapping (from valorant-api.com)
    AGENTS = {
        "jett": "add6443a-41bd-e414-f6ad-e58d267f4e95",
        "reyna": "a3bfb853-43b2-7238-a4f1-ad90e9e46bcc",
        "raze": "f94c3b30-42be-e959-889c-5aa313dba261",
        "yoru": "7f94d92c-4234-0a36-9646-3a87eb8b5c89",
        "phoenix": "eb93336a-449b-9c1b-0a54-a891f7921d69",
        "neon": "bb2a4828-46eb-8cd1-e765-15848195d751",
        "iso": "0e38b510-41a8-5780-5e8f-568b2a4f2d6c",
        "breach": "5f8d3a7f-467b-97f3-062c-13acf203c006",
        "skye": "6f2a04ca-43e0-be17-7f36-b3908627744d",
        "kayo": "601dbbe7-43ce-be57-2a40-4abd24953621",
        "sova": "320b2a48-4d9b-a075-30f1-1f93a9b638fa",
        "fade": "dade69b4-4f5a-8528-247b-219e5a1facd6",
        "gekko": "e370fa57-4757-3604-3648-499e1f642d3f",
        "brimstone": "9f0d8ba9-4140-b941-57d3-a7ad57c6b417",
        "viper": "707eab51-4836-f488-046a-cda6bf494859",
        "omen": "8e253930-4c05-31dd-1b6c-968525494517",
        "astra": "41fb69c1-4189-7b37-f117-bcaf1e96f1bf",
        "harbor": "95b78ed7-4637-86d9-7e41-71ba8c293152",
        "clove": "1dbf2edd-4729-0984-3115-daa07f8ac5f4",
        "killjoy": "1e58de9c-4950-5125-93e9-a0aee9f98746",
        "cypher": "117ed9e3-49f3-6512-3ccf-0cada7e3823b",
        "sage": "569fdd95-4d10-43ab-ca70-79becc718b46",
        "chamber": "22697a3d-45bf-8dd7-4fec-84a9e28c69d7",
        "deadlock": "cc8b64c8-4b25-4ff9-6e7f-37b4da43d235",
        "vyse": "efba5359-4016-a1e5-7626-b1ae76895940",
        "tejo": "a5c69e96-4be0-4bd7-ad6e-3edb91c907b1",
    }
    
    # Rank tiers mapping
    RANKS = {
        0: "Unranked",
        1: "Unused", 2: "Unused", 3: "Iron 1", 4: "Iron 2", 5: "Iron 3",
        6: "Bronze 1", 7: "Bronze 2", 8: "Bronze 3",
        9: "Silver 1", 10: "Silver 2", 11: "Silver 3",
        12: "Gold 1", 13: "Gold 2", 14: "Gold 3",
        15: "Platinum 1", 16: "Platinum 2", 17: "Platinum 3",
        18: "Diamond 1", 19: "Diamond 2", 20: "Diamond 3",
        21: "Ascendant 1", 22: "Ascendant 2", 23: "Ascendant 3",
        24: "Immortal 1", 25: "Immortal 2", 26: "Immortal 3",
        27: "Radiant"
    }
    
    # Map ID to readable name mapping
    MAPS = {
        "ascent": "Ascent",
        "duality": "Bind",
        "bonsai": "Split",
        "triad": "Haven",
        "port": "Icebox",
        "foxtrot": "Breeze",
        "canyon": "Fracture",
        "pitt": "Pearl",
        "jam": "Lotus",
        "juliett": "Sunset",
        "infinity": "Abyss",
        "range": "The Range"
    }
    
    def __init__(self):
        """Initialize the Valorant client with auto-detected region."""
        self.lockfile_path = Path(os.environ.get("LOCALAPPDATA", "")) / "Riot Games" / "Riot Client" / "Config" / "lockfile"
        self.log_path = Path(os.environ.get("LOCALAPPDATA", "")) / "VALORANT" / "Saved" / "Logs" / "ShooterGame.log"
        
        # Will be auto-detected
        self.region = None
        self.shard = None
        
        # Initialize from lockfile
        self.lockfile_data = None
        self.local_headers = None
        self.local_url = None
        
        # Remote API data
        self.puuid = None
        self.access_token = None
        self.entitlements_token = None
        self.client_version = None
        self.client_platform = self._get_client_platform()
        
        # Caches
        self.player_names_cache: Dict[str, str] = {}
        self.player_rank_cache: Dict[str, int] = {}
    
    def _get_client_platform(self) -> str:
        """Get the base64 encoded client platform."""
        platform = {
            "platformType": "PC",
            "platformOS": "Windows",
            "platformOSVersion": "10.0.19042.1.256.64bit",
            "platformChipset": "Unknown"
        }
        return base64.b64encode(json.dumps(platform).encode()).decode()
    
    def _detect_region_from_log(self) -> tuple:
        """Auto-detect region and shard from ShooterGame.log."""
        try:
            if not self.log_path.exists():
                return None, None
            
            with open(self.log_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
            
            # Look for glz URLs which contain region and shard
            # Pattern: https://glz-{region}-1.{shard}.a.pvp.net
            match = re.search(r'https://glz-([a-z]+)-1\.([a-z]+)\.a\.pvp\.net', content)
            if match:
                region = match.group(1)
                shard = match.group(2)
                return region, shard
            
            # Alternative: look for pd URLs
            # Pattern: https://pd.{shard}.a.pvp.net
            match = re.search(r'https://pd\.([a-z]+)\.a\.pvp\.net', content)
            if match:
                shard = match.group(1)
                # Map shard to region
                shard_to_region = {
                    "na": "na", "eu": "eu", "ap": "ap", "kr": "kr"
                }
                region = shard_to_region.get(shard, shard)
                return region, shard
                
        except Exception as e:
            pass
        
        return None, None
    
    def _read_lockfile(self) -> bool:
        """Read the Riot Client lockfile to get local API credentials."""
        try:
            if not self.lockfile_path.exists():
                print(f"❌ Lockfile not found at: {self.lockfile_path}")
                print("   Make sure Valorant is running!")
                return False
            
            with open(self.lockfile_path, 'r') as f:
                content = f.read()
            
            # Format: name:pid:port:password:protocol
            parts = content.split(':')
            if len(parts) < 5:
                print("❌ Invalid lockfile format")
                return False
            
            self.lockfile_data = {
                "name": parts[0],
                "pid": parts[1],
                "port": parts[2],
                "password": parts[3],
                "protocol": parts[4]
            }
            
            # Setup local API connection
            auth = base64.b64encode(f"riot:{self.lockfile_data['password']}".encode()).decode()
            self.local_headers = {
                "Authorization": f"Basic {auth}",
                "Content-Type": "application/json"
            }
            self.local_url = f"https://127.0.0.1:{self.lockfile_data['port']}"
            
            return True
            
        except Exception as e:
            print(f"❌ Error reading lockfile: {e}")
            return False
    
    def _local_request(self, endpoint: str, method: str = "GET", data: dict = None) -> Optional[dict]:
        """Make a request to the local Riot Client API."""
        try:
            url = f"{self.local_url}{endpoint}"
            
            if method == "GET":
                response = requests.get(url, headers=self.local_headers, verify=False, timeout=5)
            elif method == "POST":
                response = requests.post(url, headers=self.local_headers, json=data, verify=False, timeout=5)
            elif method == "PUT":
                response = requests.put(url, headers=self.local_headers, json=data, verify=False, timeout=5)
            else:
                return None
            
            if response.status_code == 200:
                return response.json()
            return None
                
        except Exception:
            return None
    
    def _remote_request(self, url: str, method: str = "GET", data: dict = None) -> Optional[dict]:
        """Make a request to the remote Valorant API."""
        headers = {
            "X-Riot-ClientPlatform": self.client_platform,
            "X-Riot-ClientVersion": self.client_version or "release-09.00-shipping-28-2621312",
            "X-Riot-Entitlements-JWT": self.entitlements_token,
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        
        try:
            if method == "GET":
                response = requests.get(url, headers=headers, verify=False, timeout=10)
            elif method == "POST":
                response = requests.post(url, headers=headers, json=data or {}, verify=False, timeout=10)
            elif method == "PUT":
                response = requests.put(url, headers=headers, json=data, verify=False, timeout=10)
            else:
                return None
            
            if response.status_code == 200:
                return response.json()
            return None
                
        except Exception:
            return None
    
    def activate(self) -> bool:
        """Activate the client by reading lockfile and getting auth tokens."""
        print("  ✧ waking up... ✧")
        
        if not self._read_lockfile():
            return False
        
        print("  ♡ found lockfile~")
        
        # Get entitlements (contains access token and entitlements)
        entitlements = self._local_request("/entitlements/v1/token")
        if entitlements:
            self.access_token = entitlements.get("accessToken")
            self.entitlements_token = entitlements.get("token")
            self.puuid = entitlements.get("subject")
            print("  ♡ got auth tokens~")
        else:
            print("  (╥﹏╥) couldn't get auth tokens...")
            return False
        
        # Auto-detect region from log
        self.region, self.shard = self._detect_region_from_log()
        if self.region and self.shard:
            print(f"  ♡ detected region: {self.region.upper()}")
        else:
            # Fallback to session info
            sessions = self._local_request("/product-session/v1/external-sessions")
            if sessions:
                for session_data in sessions.values():
                    args = session_data.get("launchConfiguration", {}).get("arguments", [])
                    for arg in args:
                        if "-ares-deployment=" in arg:
                            self.region = arg.split("=")[1]
                            self.shard = self.region
                            break
            
            if not self.region:
                self.region = "eu"
                self.shard = "eu"
            print(f"  ♡ using region: {self.region.upper()}")
        
        # Get client version from sessions
        sessions = self._local_request("/product-session/v1/external-sessions")
        if sessions:
            for session_data in sessions.values():
                if "version" in session_data:
                    self.client_version = session_data["version"]
                    break
        
        if not self.client_version:
            self.client_version = "release-09.00-shipping-28-2621312"
        
        print(f"  ♡ client version: {self.client_version[:20]}...")
        print("")
        print("  ╭───────────────────────────────────────╮")
        print("  │  ✧･ﾟ✧ ready to slay! ✧･ﾟ✧           │")
        print("  ╰───────────────────────────────────────╯")
        print("")
        return True
    
    def _get_glz_url(self, endpoint: str) -> str:
        """Get the GLZ (game logic) URL for an endpoint."""
        return f"https://glz-{self.region}-1.{self.shard}.a.pvp.net{endpoint}"
    
    def _get_pd_url(self, endpoint: str) -> str:
        """Get the PD (player data) URL for an endpoint."""
        return f"https://pd.{self.shard}.a.pvp.net{endpoint}"
    
    def get_pregame_player(self) -> Optional[dict]:
        """Get the current pre-game match info for the player."""
        url = self._get_glz_url(f"/pregame/v1/players/{self.puuid}")
        return self._remote_request(url)
    
    def get_pregame_match(self, match_id: str) -> Optional[dict]:
        """Get pre-game match details."""
        url = self._get_glz_url(f"/pregame/v1/matches/{match_id}")
        return self._remote_request(url)
    
    def get_coregame_player(self) -> Optional[dict]:
        """Get the current game match info for the player."""
        url = self._get_glz_url(f"/core-game/v1/players/{self.puuid}")
        return self._remote_request(url)
    
    def get_coregame_match(self, match_id: str) -> Optional[dict]:
        """Get current game match details."""
        url = self._get_glz_url(f"/core-game/v1/matches/{match_id}")
        return self._remote_request(url)
    
    def select_agent(self, match_id: str, agent_id: str) -> Optional[dict]:
        """Select (hover) an agent in pre-game."""
        url = self._get_glz_url(f"/pregame/v1/matches/{match_id}/select/{agent_id}")
        return self._remote_request(url, method="POST")
    
    def lock_agent(self, match_id: str, agent_id: str) -> Optional[dict]:
        """Lock in an agent in pre-game."""
        url = self._get_glz_url(f"/pregame/v1/matches/{match_id}/lock/{agent_id}")
        return self._remote_request(url, method="POST")
    
    def get_player_names(self, puuids: List[str]) -> Dict[str, str]:
        """Get player names from their PUUIDs."""
        uncached = [p for p in puuids if p not in self.player_names_cache]
        
        if uncached:
            url = self._get_pd_url("/name-service/v2/players")
            headers = {
                "X-Riot-ClientPlatform": self.client_platform,
                "X-Riot-ClientVersion": self.client_version,
                "X-Riot-Entitlements-JWT": self.entitlements_token,
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json"
            }
            
            try:
                response = requests.put(url, headers=headers, json=uncached, verify=False, timeout=10)
                if response.status_code == 200:
                    result = response.json()
                    for player in result:
                        game_name = player.get('GameName', '')
                        tag_line = player.get('TagLine', '')
                        if game_name:
                            name = f"{game_name}#{tag_line}"
                        else:
                            name = "[Hidden]"
                        self.player_names_cache[player.get('Subject', '')] = name
            except Exception:
                pass
        
        return {p: self.player_names_cache.get(p, "[Unknown]") for p in puuids}
    
    def get_player_rank(self, puuid: str) -> int:
        """Get player's competitive rank tier."""
        # Check cache first
        if puuid in self.player_rank_cache:
            return self.player_rank_cache[puuid]
        
        url = self._get_pd_url(f"/mmr/v1/players/{puuid}")
        mmr_data = self._remote_request(url)
        
        tier = 0
        
        if mmr_data:
            # Method 1: Get from LatestCompetitiveUpdate (most reliable for current rank)
            latest = mmr_data.get("LatestCompetitiveUpdate", {})
            if latest:
                tier = latest.get("TierAfterUpdate", 0)
            
            # Method 2: If still 0, check SeasonalInfoBySeasonID for highest recent tier
            if tier == 0:
                queue_skills = mmr_data.get("QueueSkills", {})
                comp_data = queue_skills.get("competitive", {})
                seasonal_info = comp_data.get("SeasonalInfoBySeasonID", {})
                
                if seasonal_info:
                    best_tier = 0
                    most_games = 0
                    for season_id, season_data in seasonal_info.items():
                        season_tier = season_data.get("CompetitiveTier", 0)
                        season_games = season_data.get("NumberOfGames", 0)
                        
                        if season_games > most_games or (season_games == most_games and season_tier > best_tier):
                            best_tier = season_tier
                            most_games = season_games
                    
                    tier = best_tier
        
        self.player_rank_cache[puuid] = tier
        return tier
    
    def get_match_history(self, puuid: str = None, end: int = 10) -> Optional[dict]:
        """Get match history for a player."""
        puuid = puuid or self.puuid
        url = self._get_pd_url(f"/match-history/v1/history/{puuid}?startIndex=0&endIndex={end}")
        return self._remote_request(url)
    
    def get_agent_name(self, agent_id: str) -> str:
        """Get agent name from ID."""
        if not agent_id:
            return "None"
        agent_id_lower = agent_id.lower()
        for name, uuid in self.AGENTS.items():
            if uuid.lower() == agent_id_lower:
                return name.capitalize()
        return "Unknown"
    
    def get_agent_id(self, agent_name: str) -> Optional[str]:
        """Get agent ID from name."""
        return self.AGENTS.get(agent_name.lower())
    
    def get_rank_name(self, tier: int) -> str:
        """Get rank name from tier number."""
        return self.RANKS.get(tier, "Unknown")
    
    def get_map_name(self, map_id: str) -> str:
        """Get readable map name from map ID."""
        if not map_id:
            return "Unknown"
        map_code = map_id.split("/")[-1].lower()
        return self.MAPS.get(map_code, map_code.capitalize())
    
    def get_mode_name(self, mode_id: str) -> str:
        """Get readable game mode name from mode ID."""
        if not mode_id:
            return "Unknown"
        mode = mode_id.split("/")[-1].lower()
        
        mode_map = {
            "competitive": "Competitive",
            "unrated": "Unrated",
            "spikerush": "Spike Rush",
            "deathmatch": "Deathmatch",
            "escalation": "Escalation",
            "replication": "Replication",
            "snowballfight": "Snowball Fight",
            "swiftplay": "Swiftplay",
            "premier": "Premier"
        }
        
        for key, value in mode_map.items():
            if key in mode:
                return value
        return mode.capitalize()


class ValorantMatchAssistant:
    """Main application for the Valorant Match Assistant."""
    
    def __init__(self):
        self.client = ValorantClient()
        self.instalock_agent = None
        self.instalock_enabled = False
        
    def run(self):
        """Main application loop."""
        print("")
        print("  ╔═══════════════════════════════════════════════════════╗")
        print("  ║                                                       ║")
        print("  ║   ♡  VALORANT MATCH ASSISTANT  ♡                     ║")
        print("  ║         ･ﾟ✧ uwu edition ✧･ﾟ                          ║")
        print("  ║                                                       ║")
        print("  ╚═══════════════════════════════════════════════════════╝")
        print("           ૮ ˶ᵔ ᵕ ᵔ˶ ა   let's get that dub~")
        print("")
        
        if not self.client.activate():
            print("\n  ╭─────────────────────────────────────╮")
            print("  │  ❌ c-couldn't connect to Valorant! │")
            print("  │     make sure the game is running   │")
            print("  │           pwease~ (◕︵◕)            │")
            print("  ╰─────────────────────────────────────╯")
            return
        
        while True:
            self.show_menu()
            choice = input("\n  ♡ what do u wanna do~? ➜ ").strip()
            
            if choice == "1":
                self.show_pregame_info()
            elif choice == "2":
                self.show_coregame_info()
            elif choice == "3":
                self.instalock_combined()
            elif choice == "4":
                self.dodge_checker()
            elif choice == "5":
                print("\n  ╭──────────────────────────────────────╮")
                print("  │   byebye~! good luck in ur games ♡  │")
                print("  │         ･ﾟ✧ (ɔ◔‿◔)ɔ ✧･ﾟ             │")
                print("  ╰──────────────────────────────────────╯\n")
                break
            else:
                print("\n  (◕︵◕) h-huh? that's not a valid option silly~")
    
    def show_menu(self):
        """Display the main menu."""
        print("")
        print("  ╭───────────────────────────────────────╮")
        print("  │         ♡ MAIN MENU ♡                │")
        print("  ├───────────────────────────────────────┤")
        print("  │  [1] 👥 see pre-game players~        │")
        print("  │  [2] 🎯 see current game players     │")
        print("  │  [3] ⚡ instalock an agent hehe      │")
        print("  │  [4] 🔮 dodge checker (slay or nay?) │")
        print("  │  [5] 🚪 exit (╥﹏╥)                   │")
        print("  ╰───────────────────────────────────────╯")
        
        if self.instalock_enabled and self.instalock_agent:
            print(f"\n  ⚡ instalock armed: {self.instalock_agent.upper()} ✧･ﾟ")
    
    def show_pregame_info(self):
        """Display pre-game match information."""
        print("\n  ✧ checking for pre-game match... ✧")
        
        pregame_player = self.client.get_pregame_player()
        
        if not pregame_player or "MatchID" not in pregame_player:
            print("\n  ╭────────────────────────────────────────╮")
            print("  │  (◕︵◕) not in agent select rn...     │")
            print("  │     queue up first silly~              │")
            print("  ╰────────────────────────────────────────╯")
            return
        
        match_id = pregame_player["MatchID"]
        
        match_data = self.client.get_pregame_match(match_id)
        
        if not match_data:
            print("  ❌ couldn't get match details (╥﹏╥)")
            return
        
        # Display map info
        map_name = self.client.get_map_name(match_data.get("MapID", ""))
        mode_name = self.client.get_mode_name(match_data.get("Mode", ""))
        
        print("")
        print("  ╭──────────────────────────────────────────────────────╮")
        print(f"  │  ♡ MATCH FOUND ♡                                    │")
        print("  ├──────────────────────────────────────────────────────┤")
        print(f"  │  🗺️  map: {map_name:42} │")
        print(f"  │  🎮 mode: {mode_name:41} │")
        
        # Check if this is a ranked mode (competitive/premier)
        mode_lower = match_data.get("Mode", "").lower()
        is_ranked_mode = "competitive" in mode_lower or "premier" in mode_lower
        
        # Get all player PUUIDs
        all_puuids = []
        my_team = None
        
        for team in match_data.get("Teams", []):
            for player in team.get("Players", []):
                all_puuids.append(player["Subject"])
                if player["Subject"] == self.client.puuid:
                    my_team = team["TeamID"]
        
        # Get player names
        names = self.client.get_player_names(all_puuids)
        
        if my_team == "Blue":
            side_text = "🔵 DEFENDERS (u go second~)"
        elif my_team == "Red":
            side_text = "🔴 ATTACKERS (u go first!)"
        else:
            side_text = f"Unknown ({my_team})"
        
        print(f"  │  🎯 side: {side_text:40} │")
        print("  ╰──────────────────────────────────────────────────────╯")
        
        # Display teams
        for team in match_data.get("Teams", []):
            team_id = team["TeamID"]
            is_my_team = team_id == my_team
            
            if is_my_team:
                print("\n  ╭─ ♡ UR TEAM (slay together~) ─────────────────────────╮")
            else:
                print("\n  ╭─ 💀 ENEMY TEAM (they're gonna lose lol) ─────────────╮")
            
            for player in team.get("Players", []):
                puuid = player["Subject"]
                name = names.get(puuid, "[Unknown]")
                
                # Check incognito
                identity = player.get("PlayerIdentity", {})
                if identity.get("Incognito", False) and name in ["[Unknown]", "[Hidden]"]:
                    name = "[Incognito]"
                
                agent = self.client.get_agent_name(player.get("CharacterID", ""))
                state = player.get("CharacterSelectionState", "")
                
                # Get account level
                account_level = identity.get("AccountLevel", 0)
                hide_level = identity.get("HideAccountLevel", False)
                
                # Only fetch rank for ranked modes, show level for casual
                if is_ranked_mode:
                    tier = self.client.get_player_rank(puuid)
                    rank_info = self.client.get_rank_name(tier)
                else:
                    if hide_level:
                        rank_info = "Lvl ???"
                    else:
                        rank_info = f"Lvl {account_level}"
                
                # Determine lock status
                if state == "locked":
                    status = "🔒"
                elif state == "selected":
                    status = "👆"
                else:
                    status = "⏳"
                
                is_me = " ♡" if puuid == self.client.puuid else ""
                print(f"  │  {status} {name:18} │ {agent:10} │ {rank_info:10}{is_me}")
            
            print("  ╰────────────────────────────────────────────────────────╯")
    
    def show_coregame_info(self):
        """Display current game match information."""
        print("\n🔍 Checking for active game...")
        
        coregame_player = self.client.get_coregame_player()
        
        if not coregame_player or "MatchID" not in coregame_player:
            print("❌ Not currently in an active game.")
            return
        
        match_id = coregame_player["MatchID"]
        print(f"✅ Found active game!")
        
        match_data = self.client.get_coregame_match(match_id)
        
        if not match_data:
            print("❌ Failed to get match details.")
            return
        
        # Display map info
        map_name = self.client.get_map_name(match_data.get("MapID", ""))
        mode_name = self.client.get_mode_name(match_data.get("ModeID", ""))
        print(f"\n🗺️  Map: {map_name}")
        print(f"🎮 Mode: {mode_name}")
        
        # Get all player PUUIDs
        all_puuids = []
        my_team = None
        
        for player in match_data.get("Players", []):
            all_puuids.append(player["Subject"])
            if player["Subject"] == self.client.puuid:
                my_team = player.get("TeamID")
        
        # Get player names
        names = self.client.get_player_names(all_puuids)
        
        # Group players by team
        teams = {}
        for player in match_data.get("Players", []):
            team_id = player.get("TeamID", "Unknown")
            if team_id not in teams:
                teams[team_id] = []
            teams[team_id].append(player)
        
        # Display teams
        for team_id, players in teams.items():
            is_my_team = team_id == my_team
            team_emoji = "🟢" if is_my_team else "🔴"
            team_label = "YOUR TEAM" if is_my_team else "ENEMY TEAM"
            
            print(f"\n{team_emoji} {team_label}")
            print("-" * 45)
            
            for player in players:
                puuid = player["Subject"]
                name = names.get(puuid, "[Unknown]")
                agent = self.client.get_agent_name(player.get("CharacterID", ""))
                
                # Get real rank
                tier = self.client.get_player_rank(puuid)
                rank = self.client.get_rank_name(tier)
                
                is_me = " ⭐" if puuid == self.client.puuid else ""
                print(f"  🎮 {name:20} | {agent:10} | {rank}{is_me}")
    
    def instalock_combined(self):
        """Combined instalock: setup agent and immediately start waiting."""
        print("")
        print("  ╭───────────────────────────────────────────╮")
        print("  │     ⚡ INSTALOCK MODE ⚡                  │")
        print("  │  ･ﾟ✧ yoink that agent hehe ✧･ﾟ          │")
        print("  ├───────────────────────────────────────────┤")
        print("  │  ⚠️  this might be against ToS...        │")
        print("  │     but we're just a little silly >///<  │")
        print("  ╰───────────────────────────────────────────╯")
        
        self._show_agent_list()
        agent_name = input("\n  ♡ which agent do u want babe~? ➜ ").strip().lower()
        
        agent_id = self.client.get_agent_id(agent_name)
        if not agent_id:
            print(f"\n  (◕︵◕) i don't know that agent... '{agent_name}'")
            return
        
        self.instalock_agent = agent_name
        self.instalock_enabled = True
        
        print(f"\n  ╭───────────────────────────────────────────╮")
        print(f"  │  ✧ ARMED: {agent_name.upper():32} │")
        print(f"  │  waiting for match... ૮ ˶ᵔ ᵕ ᵔ˶ ა        │")
        print(f"  │  (ctrl+c to cancel~)                     │")
        print(f"  ╰───────────────────────────────────────────╯\n")
        
        try:
            check_count = 0
            spinner = ["♡", "♥", "💕", "💗", "💖", "💝"]
            while True:
                check_count += 1
                s = spinner[check_count % len(spinner)]
                sys.stdout.write(f"\r  {s} checking for match... ({check_count}) {s}   ")
                sys.stdout.flush()
                
                pregame_player = self.client.get_pregame_player()
                
                if pregame_player and "MatchID" in pregame_player:
                    match_id = pregame_player["MatchID"]
                    print(f"\n\n  ╭───────────────────────────────────────────╮")
                    print(f"  │  ✧･ﾟ MATCH FOUND ･ﾟ✧                      │")
                    print(f"  │  locking {agent_name.upper():33} │")
                    print(f"  ╰───────────────────────────────────────────╯")
                    
                    # Try to lock immediately (multiple attempts)
                    for attempt in range(5):
                        result = self.client.lock_agent(match_id, agent_id)
                        if result:
                            print(f"\n  ✧･ﾟ✧ YOINK! locked {agent_name.upper()} in ~{attempt * 50}ms ✧･ﾟ✧")
                            print(f"  ૮ ˶ᵔ ᵕ ᵔ˶ ა hehe that was fast~")
                            self.instalock_enabled = False
                            return
                        time.sleep(0.05)
                    
                    # If direct lock failed, try select then lock
                    print("  trying select + lock...")
                    self.client.select_agent(match_id, agent_id)
                    time.sleep(0.05)
                    result = self.client.lock_agent(match_id, agent_id)
                    
                    if result:
                        print(f"\n  ✧･ﾟ✧ YOINK! locked {agent_name.upper()}! ✧･ﾟ✧")
                    else:
                        print(f"\n  (╥﹏╥) couldn't lock... someone stole {agent_name}...")
                    
                    self.instalock_enabled = False
                    return
                
                time.sleep(0.3)
                
        except KeyboardInterrupt:
            print("\n\n  ♡ instalock cancelled~ that's okay! ♡")
            self.instalock_enabled = False
    
    def dodge_checker(self):
        """Check teammate stats to decide if you should dodge."""
        print("")
        print("  ╭───────────────────────────────────────────╮")
        print("  │     🔮 DODGE CHECKER 🔮                   │")
        print("  │   ･ﾟ✧ slay or nay? let's see~ ✧･ﾟ       │")
        print("  ╰───────────────────────────────────────────╯")
        
        pregame_player = self.client.get_pregame_player()
        
        if not pregame_player or "MatchID" not in pregame_player:
            print("\n  ╭────────────────────────────────────────╮")
            print("  │  (◕︵◕) not in pre-game...             │")
            print("  │     queue up first cutie~              │")
            print("  ╰────────────────────────────────────────╯")
            return
        
        match_id = pregame_player["MatchID"]
        match_data = self.client.get_pregame_match(match_id)
        
        if not match_data:
            print("  (╥﹏╥) couldn't get match data...")
            return
        
        # Find my team
        my_team_players = []
        for team in match_data.get("Teams", []):
            for player in team.get("Players", []):
                if player["Subject"] == self.client.puuid:
                    my_team_players = team.get("Players", [])
                    break
        
        if not my_team_players:
            print("  (◕︵◕) couldn't find ur team...")
            return
        
        print(f"\n  ✧ analyzing {len(my_team_players)} teammates... ✧\n")
        
        total_score = 0
        teammate_count = 0
        
        for player in my_team_players:
            puuid = player["Subject"]
            is_me = puuid == self.client.puuid
            
            if is_me:
                continue
            
            teammate_count += 1
            
            # Get real rank
            tier = self.client.get_player_rank(puuid)
            rank_name = self.client.get_rank_name(tier)
            
            # Get account level from identity
            identity = player.get("PlayerIdentity", {})
            account_level = identity.get("AccountLevel", 0)
            hide_level = identity.get("HideAccountLevel", False)
            incognito = identity.get("Incognito", False)
            
            # Get match history
            history = self.client.get_match_history(puuid, end=5)
            recent_matches = history.get("History", []) if history else []
            
            # Calculate player score
            player_score = 50
            player_flags = []
            
            # Account level analysis
            if hide_level:
                player_flags.append("🔒 level hidden (sus?)")
                player_score -= 10
            elif account_level < 30:
                player_flags.append(f"⚠️ baby account (lvl {account_level})")
                player_score -= 15
            elif account_level > 100:
                player_flags.append(f"✨ experienced (lvl {account_level})")
                player_score += 10
            else:
                player_flags.append(f"📊 lvl {account_level}")
                player_score += 5
            
            # Incognito check
            if incognito:
                player_flags.append("👻 incognito (mysterious~)")
                player_score -= 5
            
            # Rank analysis
            if tier == 0:
                player_flags.append("❓ unranked")
            elif tier >= 21:  # Ascendant+
                player_flags.append(f"👑 {rank_name} (carry us pls)")
                player_score += 20
            elif tier >= 15:  # Plat+
                player_flags.append(f"💎 {rank_name}")
                player_score += 10
            elif tier >= 9:  # Silver+
                player_flags.append(f"⚔️ {rank_name}")
                player_score += 5
            else:  # Bronze or lower
                player_flags.append(f"🥉 {rank_name}")
                player_score -= 10
            
            # Recent activity
            if len(recent_matches) == 0:
                player_flags.append("💀 no recent games (uh oh)")
                player_score -= 20
            elif len(recent_matches) < 3:
                player_flags.append("⚠️ few recent games")
                player_score -= 5
            
            total_score += player_score
            
            # Agent selection
            agent = self.client.get_agent_name(player.get("CharacterID", ""))
            state = player.get("CharacterSelectionState", "")
            lock_status = "🔒" if state == "locked" else "👆" if state == "selected" else "⏳"
            
            print(f"  ╭─ {lock_status} {agent:12} ─ Score: {player_score}/100 ─╮")
            for flag in player_flags:
                print(f"  │  {flag:40} │")
            print(f"  ╰───────────────────────────────────────────╯\n")
        
        # Calculate team average
        if teammate_count > 0:
            avg_score = total_score / teammate_count
        else:
            avg_score = 50
        
        # Final verdict
        print("  ╔═══════════════════════════════════════════╗")
        print(f"  ║  📊 TEAM SCORE: {avg_score:.0f}/100                     ║")
        print("  ╠═══════════════════════════════════════════╣")
        
        if avg_score >= 70:
            print("  ║  ✧･ﾟ✧ VERDICT: SLAY ✧･ﾟ✧                 ║")
            print("  ║  ur teammates look good! let's get it~  ║")
            print("  ║           ૮ ˶ᵔ ᵕ ᵔ˶ ა                   ║")
        elif avg_score >= 50:
            print("  ║  🤔 VERDICT: MAYBE                       ║")
            print("  ║  could go either way... good luck!      ║")
            print("  ║           (◕‿◕)                          ║")
        elif avg_score >= 30:
            print("  ║  ⚠️ VERDICT: RISKY                       ║")
            print("  ║  some red flags... be careful bestie    ║")
            print("  ║           (◕︵◕)                          ║")
        else:
            print("  ║  💀 VERDICT: DODGE                       ║")
            print("  ║  girl... run. save ur rr.               ║")
            print("  ║           (╥﹏╥)                          ║")
        
        print("  ╚═══════════════════════════════════════════╝")
        print("")
        input("  press enter to continue~ ♡ ")
    
    def _show_agent_list(self):
        """Display available agents."""
        print("")
        print("  ╭───────────────────────────────────────────────────────╮")
        print("  │              ♡ AVAILABLE AGENTS ♡                    │")
        print("  ├───────────────────────────────────────────────────────┤")
        
        duelists = ["jett", "reyna", "raze", "yoru", "phoenix", "neon", "iso"]
        initiators = ["breach", "skye", "kayo", "sova", "fade", "gekko"]
        controllers = ["brimstone", "viper", "omen", "astra", "harbor", "clove"]
        sentinels = ["killjoy", "cypher", "sage", "chamber", "deadlock", "vyse"]
        
        print("  │  ⚔️ duelists:                                         │")
        print(f"  │     {', '.join(d.capitalize() for d in duelists):51} │")
        print("  │  🔍 initiators:                                       │")
        print(f"  │     {', '.join(i.capitalize() for i in initiators):51} │")
        print("  │  💨 controllers:                                      │")
        print(f"  │     {', '.join(c.capitalize() for c in controllers):51} │")
        print("  │  🛡️ sentinels:                                        │")
        print(f"  │     {', '.join(s.capitalize() for s in sentinels):51} │")
        print("  ╰───────────────────────────────────────────────────────╯")


def main():
    """Main entry point."""
    assistant = ValorantMatchAssistant()
    assistant.run()


if __name__ == "__main__":
    main()
