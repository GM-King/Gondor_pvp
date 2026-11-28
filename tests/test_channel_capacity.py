"""Regression checks for chat channel joins using the addon under Lua 5.1."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "PetMaxxing" / ".test-runtime"))
from lupa.lua51 import LuaRuntime


class ChannelCapacity(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime()
        self.lua.execute("""
            SlashCmdList={}
            function CreateFrame() return {RegisterEvent=function() end, SetScript=function() end} end
            function InCombatLockdown() return false end
            function IsInInstance() return false,'none' end
            gp={UI={},Map={Position=function() end}}
            slots={}
            joins={}
            function GetChannelName(query)
                for slot,name in pairs(slots) do
                    if query==slot or query==name then return slot,name end
                end
                return 0
            end
            function JoinPermanentChannel(name) joins[#joins+1]=name end
            function JoinTemporaryChannel(name) joins[#joins+1]=name end
            function LeaveChannelByName(name) slots[GetChannelName(name)]=nil end
            function SwapChatChannelByLocalID(a,b) slots[a],slots[b]=slots[b],slots[a] end
            function tick(count, event)
                for _=1,count do
                    if event then gp.Network.OnEvent(event) end
                    gp.Network.Update(.5)
                end
            end
        """)
        load = self.lua.eval("function(source) assert(loadstring(source))('Gondor_PvP',gp) end")
        for module in ("Core.lua", "Network.lua"):
            load((ROOT / module).read_text(encoding="utf-8"))
        self.lua.execute("gp.Initialize(); gp.Network.Prune=function() end")

    def test_full_channels_allow_swaps_and_defer_competing_joins(self):
        self.lua.execute("""
            for i=1,20 do slots[i]='Channel'..i end
            slots[1]='gcfrpvp'
            gp.db.settings.channel='Custom'
            gp.db.settings.gcfrpvpNumber=3
            gp.Network.ConfigureChannelNumber()
            tick(40,'CHANNEL_UI_UPDATE')
            assert(#joins==0 and slots[3]=='gcfrpvp' and slots[1]=='Channel3')
            slots[20]=nil
            tick(1,'CHANNEL_UI_UPDATE')
            assert(#joins==1 and joins[1]=='Custom')
            gp.Network.JoinChannel('Another')
            tick(10,'CHAT_MSG_CHANNEL_NOTICE')
            assert(#joins==1)
            slots[20]='Custom'
            tick(40,'CHANNEL_UI_UPDATE')
            assert(#joins==1)
            slots[19]=nil
            tick(1,'CHANNEL_UI_UPDATE')
            assert(#joins==2 and joins[2]=='Another')
        """)

    def test_channel_list_capacity_blocks_placeholder_for_visible_gap(self):
        self.lua.execute("""
            slots[1],slots[4],slots[6]='gcfrpvp','Trade','LocalDefense'
            local membership=20
            function GetChannelList()
                local channels={}
                for i=1,membership do
                    channels[#channels+1]=i
                    channels[#channels+1]='Member'..i
                    channels[#channels+1]=false
                end
                return unpack(channels)
            end
            gp.db.settings.gcfrpvpNumber=3
            gp.Network.ConfigureChannelNumber()
            tick(40,'CHAT_MSG_CHANNEL_NOTICE')
            assert(#joins==0)
            membership=3
            local confirmed=0
            for _=1,60 do
                tick(1)
                if #joins>confirmed then
                    confirmed=confirmed+1
                    local free=1
                    while slots[free] do free=free+1 end
                    slots[free]=joins[confirmed]
                end
            end
            assert(slots[1]=='Trade' and slots[2]=='LocalDefense' and slots[3]=='gcfrpvp')
            assert(#joins==2 and not next(gp.db.channelPlaceholders))
        """)

    def test_timed_out_join_stays_quiet_and_cleans_late_placeholder(self):
        self.lua.execute("""
            slots[1],slots[4]='gcfrpvp','Trade'
            gp.db.settings.gcfrpvpNumber=3
            gp.Network.ConfigureChannelNumber()
            tick(100,'CHAT_MSG_CHANNEL_NOTICE')
            assert(#joins==1)
            slots[2]=joins[1]
            tick(40,'CHANNEL_UI_UPDATE')
            assert(#joins==1 and not slots[2] and not next(gp.db.channelPlaceholders))
            slots[2],slots[3]='General','Defense'
            tick(40,'CHANNEL_UI_UPDATE')
            assert(#joins==1 and slots[3]=='gcfrpvp' and slots[1]=='Defense' and slots[2]=='General')
        """)

    def test_placeholder_that_lands_outside_first_free_slot_is_removed(self):
        self.lua.execute("""
            slots[1]='gcfrpvp'
            gp.db.settings.gcfrpvpNumber=3
            gp.Network.ConfigureChannelNumber()
            tick(1)
            assert(#joins==1)
            slots[5]=joins[1]
            tick(100,'CHANNEL_UI_UPDATE')
            assert(#joins==1 and not slots[5] and not next(gp.db.channelPlaceholders))
        """)

    def test_rejected_join_retries_only_after_target_changes(self):
        self.lua.execute("""
            slots[1]='gcfrpvp'
            function JoinTemporaryChannel(name)
                joins[#joins+1]=name
                return false
            end
            gp.db.settings.gcfrpvpNumber=3
            gp.Network.ConfigureChannelNumber()
            tick(100,'CHAT_MSG_CHANNEL_NOTICE')
            gp.Network.OnEvent('PLAYER_ENTERING_WORLD')
            tick(20)
            assert(#joins==1)
            gp.db.settings.gcfrpvpNumber=2
            gp.Network.ConfigureChannelNumber()
            tick(40,'CHANNEL_UI_UPDATE')
            assert(#joins==2)
        """)
