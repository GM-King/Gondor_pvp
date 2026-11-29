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
            function InCombatLockdown() return combat end
            function IsInInstance() return false,'none' end
            gp={UI={},Map={Position=function() end}}
            slots={}
            joins,leaves,swaps,inactive={},{},{},{}
            combat=false
            function GetChannelName(query)
                for slot,name in pairs(slots) do
                    if (query==slot or query==name) and not inactive[name] then return slot,name end
                end
                return 0
            end
            function JoinPermanentChannel(name) joins[#joins+1]=name end
            function GetChannelList()
                local list={}
                for slot=1,20 do
                    local name=slots[slot]
                    if name then
                        list[#list+1]=slot
                        list[#list+1]=name
                        list[#list+1]=inactive[name] or false
                    end
                end
                return unpack(list)
            end
            function JoinTemporaryChannel() error('Must not join a filler channel') end
            function LeaveChannelByName(name)
                leaves[#leaves+1]=name
                slots[GetChannelName(name)]=nil
            end
            C_ChatInfo={SwapChatChannelsByChannelIndex=function(a,b)
                assert(not combat and slots[a])
                swaps[#swaps+1]={a,b}
                slots[a],slots[b]=slots[b],slots[a]
            end}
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

    def test_full_capacity_then_serial_joins(self):
        self.lua.execute("""
            for i=1,20 do slots[i]='Channel'..i end
            slots[1]='gcfrpvp'
            gp.db.settings.channel='Custom'
            gp.db.settings.gcfrpvpNumber=3
            gp.Network.ConfigureChannelNumber()
            tick(40,'CHANNEL_UI_UPDATE')
            assert(#joins==0 and #swaps==0)
            slots[20]=nil
            tick(10,'CHANNEL_UI_UPDATE')
            assert(#joins==1 and joins[1]=='Custom')
            gp.Network.JoinChannel('Another')
            slots[19]=nil
            tick(5,'CHAT_MSG_CHANNEL_NOTICE')
            assert(#joins==1)
            slots[19]='Custom'
            tick(12,'CHANNEL_UI_UPDATE')
            assert(#joins==2 and joins[2]=='Another')
            slots[20]='Another'
            tick(30,'CHANNEL_UI_UPDATE')
            assert(#joins==2 and #swaps==0)
        """)

    def test_saved_layout_closes_both_gaps_and_preserves_names_and_order(self):
        self.lua.execute("""
            slots={[1]='LocalDefense',[2]='General',[3]='gcfrpvp',[5]='Trade - English 6',
                [7]='Services',[8]='Trade',[9]='LookingForGroup 6'}
            inactive['Trade - English 6']=true
            gp.db.settings.gcfrpvpNumber=3
            gp.Network.ConfigureChannelNumber()
            tick(1)
            assert(#swaps==0)
            tick(40,'CHANNEL_UI_UPDATE')
            assert(table.concat(slots,',')=='LocalDefense,General,gcfrpvp,Trade - English 6,Services,Trade,LookingForGroup 6')
            assert(not slots[8] and not slots[9] and #swaps==4 and #joins==0 and #leaves==0)
            slots[2],slots[3]=slots[3],slots[2]
            tick(40,'CHANNEL_UI_UPDATE')
            assert(slots[2]=='gcfrpvp' and slots[3]=='General' and #swaps==4)
            gp.Network.OnEvent('PLAYER_ENTERING_WORLD',false,true)
            tick(40)
            assert(slots[2]=='gcfrpvp' and #swaps==4)
            slots[7],slots[10]=nil,'LookingForGroup 18'
            gp.Network.OnEvent('ZONE_CHANGED_NEW_AREA')
            tick(1)
            assert(slots[10]=='LookingForGroup 18')
            tick(30,'CHANNEL_UI_UPDATE')
            assert(slots[2]=='gcfrpvp' and slots[7]=='LookingForGroup 18' and not slots[10])
            assert(#swaps==5 and #joins==0 and #leaves==0)
        """)

    def test_automatic_repairs_leading_gaps_and_cleans_saved_placeholders(self):
        self.lua.execute("""
            local old='GondorPvPSlot123456789X8'
            slots={[2]='General',[3]=old,[5]='gcfrpvp',[7]='LookingForGroup 6',[8]='GondorPvPSlot222222222X1'}
            gp.db.channelPlaceholders={[old]=true,General=true}
            gp.Network.ConfigureChannelNumber()
            combat=true
            tick(15)
            assert(#swaps==0 and #leaves==0)
            combat=false
            gp.Network.OnEvent('PLAYER_REGEN_ENABLED')
            tick(40)
            assert(#leaves==1 and leaves[1]==old and not next(gp.db.channelPlaceholders))
            assert(table.concat(slots,',')=='General,gcfrpvp,LookingForGroup 6,GondorPvPSlot222222222X1')
            assert(not slots[7] and not slots[8] and #joins==0)
        """)

    def test_new_join_honors_preference_without_reordering_other_channels(self):
        self.lua.execute("""
            slots={'General','Trade','LookingForGroup 6'}
            gp.db.settings.gcfrpvpNumber=2
            gp.Network.ConfigureChannelNumber()
            tick(5)
            assert(#joins==1 and joins[1]=='gcfrpvp' and #swaps==0)
            slots[4]='gcfrpvp'
            tick(30,'CHAT_MSG_CHANNEL_NOTICE')
            assert(table.concat(slots,',')=='General,gcfrpvp,Trade,LookingForGroup 6')
        """)

    def test_unchanged_layout_does_not_repeat_an_unconfirmed_swap(self):
        self.lua.execute("""
            slots={[1]='gcfrpvp',[3]='Trade'}
            local swap=C_ChatInfo.SwapChatChannelsByChannelIndex
            C_ChatInfo.SwapChatChannelsByChannelIndex=function(a,b)
                swaps[#swaps+1]={a,b}
            end
            gp.Network.ConfigureChannelNumber()
            tick(40,'CHANNEL_UI_UPDATE')
            assert(#swaps==1)
            C_ChatInfo.SwapChatChannelsByChannelIndex=swap
            slots[4]='General'
            tick(30,'CHANNEL_UI_UPDATE')
            assert(#swaps==3 and table.concat(slots,',')=='gcfrpvp,Trade,General')
        """)

    def test_channel_events_do_not_duplicate_an_in_flight_swap(self):
        self.lua.execute("""
            slots={[1]='General',[3]='Trade',[5]='gcfrpvp'}
            local swap=C_ChatInfo.SwapChatChannelsByChannelIndex
            local pending
            C_ChatInfo.SwapChatChannelsByChannelIndex=function(from,to)
                assert(not pending)
                pending={from,to}
            end
            gp.Network.ConfigureChannelNumber()
            tick(5,'CHANNEL_UI_UPDATE')
            assert(pending[1]==3 and pending[2]==2 and #swaps==0)
            tick(3,'CHAT_MSG_CHANNEL_NOTICE')
            swap(unpack(pending)); pending=nil
            tick(4,'CHANNEL_UI_UPDATE')
            assert(pending[1]==5 and pending[2]==3 and #swaps==1)
            swap(unpack(pending)); pending=nil
            tick(15,'CHANNEL_UI_UPDATE')
            assert(not pending and #swaps==2 and table.concat(slots,',')=='General,Trade,gcfrpvp')
        """)
