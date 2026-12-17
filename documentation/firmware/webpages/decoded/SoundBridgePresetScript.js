// This code is based on code contributed by Thomas Fanning.  Thanks, Tom!
// (c) 2005 Roku, LLC. All rights reserved.
var gDragData = null;
function DragData(inBool)
{
this.findPick = inBool;
this.pickElement = null;
this.pickHeight = null;
this.pickID = null;
this.pickOffset = null;
this.nextX = this.startX = 0;
this.nextY = this.startY = 0;
}
function FillSlot(inElement, inIndex)
{
inElement.innerHTML = '';
if( inIndex < 7 )
{
inElement.innerHTML = "A"+inIndex+"&nbsp;";
}
else if( inIndex < 13 )
{
inElement.innerHTML = "B"+(inIndex-6)+"&nbsp;";
}
else if( inIndex < 19 )
{
inElement.innerHTML = "C"+(inIndex-12)+"&nbsp;";
}
}
function FindPick(inBool, inEvent)
{
if (gDragData) return;
gDragData = new DragData(inBool);
var theEvent = (window.event || inEvent);
if (theEvent.preventDefault) theEvent.preventDefault(true);
}
function Pick(inElement, inEvent)
{
if (gDragData && gDragData.findPick)
{
gDragData.pickElement = inElement;
gDragData.findPick = false;
gDragData.pickHeight = inElement.offsetHeight;
gDragData.pickOffset = 0;
gDragData.pickID = parseInt(inElement.id.substr(6));
inElement.style.background="#dddddd";
inElement.style.zIndex = "100";
var theEvent = (window.event || inEvent);
if (theEvent.pageX)
{
gDragData.startX = theEvent.pageX;
gDragData.startY = theEvent.pageY;
}
else if (theEvent.clientX)
{
gDragData.startX = theEvent.clientX;
gDragData.startY = theEvent.clientY;
}
gDragData.nextX = gDragData.startX;
gDragData.nextY = gDragData.startY;
theEvent.cancelBubble = true;
}
}
function Drag(inEvent)
{
var index, theElement, theSlot;
if (!gDragData || !gDragData.pickElement) return;
theElement = gDragData.pickElement;
var theEvent = (window.event || inEvent);
var units = ((typeof theElement.style.top) == "string") ? "px" : 0;
var delX, delY;
if (theEvent.pageX || theEvent.pageY)
{
gDragData.nextX = theEvent.pageX;
gDragData.nextY = theEvent.pageY;
}
else if (theEvent.clientX || theEvent.clientY)
{
gDragData.nextX = theEvent.clientX;
gDragData.nextY = theEvent.clientY;
}
delX = gDragData.nextX - gDragData.startX;
delY = gDragData.nextY - gDragData.startY;
theElement.style.left = delX + units;
theElement.style.top = delY + units;
theEvent.cancelBubble = true;
for (index = 1; (theElement = document.getElementById("Preset"+index)) != null; index++)
{
if (index != gDragData.pickID)
theElement.style.top = 0 + units;
if( (theSlot = document.getElementById("Slot"+index)) != null)
FillSlot(theSlot,index);
}
index--;
gDragData.pickOffset = Math.round(delY/gDragData.pickHeight);
if (gDragData.pickOffset != 0)
{
var theShift = (gDragData.pickOffset > 0) ? -1 : 1;
index = (index < gDragData.pickID + gDragData.pickOffset) ? index : gDragData.pickID + gDragData.pickOffset;
if (index < 1) index = 1;
gDragData.pickOffset = index - gDragData.pickID;
if( (theSlot = document.getElementById("Slot"+gDragData.pickID)) != null)
FillSlot(theSlot,gDragData.pickID+gDragData.pickOffset);
for ( ; index != gDragData.pickID; index += theShift)
{
if (theElement = document.getElementById("Preset"+index))
theElement.style.top = theShift*gDragData.pickHeight + units;
if( (theSlot = document.getElementById("Slot"+index)) != null)
FillSlot(theSlot,(index+theShift));
}
}
}
function Drop(inEvent)
{
var index, theElement;
if (!gDragData || !gDragData.pickElement) return;
theElement = gDragData.pickElement;
var theEvent = (window.event || inEvent);
var units = ((typeof theElement.style.top) == "string") ? "px" : 0;
theElement.style.top = 0 + units;
theElement.style.left = 0 + units;
theElement.style.zIndex = "0";
theElement.style.background="transparent";
for (index = 1; (theElement = document.getElementById("Preset"+index)) != null; index++)
{
theElement.style.top = 0 + units;
}
if (gDragData.pickOffset != 0)
{
var theSlot;
var theShift = (gDragData.pickOffset > 0) ? -1 : 1;
var thePickData = new Object();
thePickData.name     = document.forms[0].elements["PresetName?" + gDragData.pickID].value;
thePickData.url      = document.forms[0].elements["PresetLocation?"  + gDragData.pickID].value;
thePickData.urlState = document.forms[0].elements["PresetLocation?"  + gDragData.pickID].disabled;
thePickData.presetNum = document.forms[0].elements["PresetNum?" + gDragData.pickID].value;
var theMenu, menuIndex;
var theMenuData = gStationData[gDragData.pickID];
for (index = gDragData.pickID; index != gDragData.pickID + gDragData.pickOffset; index -= theShift)
{
document.forms[0].elements["PresetName?" + index].value
= document.forms[0].elements["PresetName?" + (index - theShift)].value;
document.forms[0].elements["PresetLocation?"  + index].value
= document.forms[0].elements["PresetLocation?"  + (index - theShift)].value;
document.forms[0].elements["PresetLocation?"  + index].disabled
= document.forms[0].elements["PresetLocation?"  + (index - theShift)].disabled;
document.forms[0].elements["PresetNum?"  + index].value
= document.forms[0].elements["PresetNum?"  + (index - theShift)].value;
gStationData[index] = gStationData[(index - theShift)];
theMenu = document.forms[0].elements["PresetKind?" + index];
for (menuIndex = 0; menuIndex < gStationData[index].labels.length; menuIndex++)
{
theMenu.options[menuIndex].innerHTML = gStationData[index].labels[menuIndex];
theMenu.options[menuIndex].value     = gStationData[index].values[menuIndex];
}
theMenu.selectedIndex = gStationData[index].currentIndex;
theMenu.disabled      = gStationData[index].state;
if( (theSlot = document.getElementById("Slot"+index)) != null)
FillSlot(theSlot,index);
}
document.forms[0].elements["PresetName?" + index].value    = thePickData.name;
document.forms[0].elements["PresetLocation?"  + index].value    = thePickData.url;
document.forms[0].elements["PresetLocation?"  + index].disabled = thePickData.urlState;
document.forms[0].elements["PresetNum?"       + index].value    = thePickData.presetNum;
if( (theSlot = document.getElementById("Slot"+index)) != null)
FillSlot(theSlot,index);
gStationData[index] = theMenuData;
theMenu = document.forms[0].elements["PresetKind?" + index];
for (menuIndex = 0; menuIndex < gStationData[index].labels.length; menuIndex++)
{
theMenu.options[menuIndex].innerHTML = gStationData[index].labels[menuIndex];
theMenu.options[menuIndex].value     = gStationData[index].values[menuIndex];
}
theMenu.selectedIndex = gStationData[index].currentIndex;
theMenu.disabled      = gStationData[index].state;
}		
gDragData = null;
}
var	gStationData;
function InitData()
{
var index, theMenu, theURLKind, theSlot;
gStationData = new Array();
for (index = 1; (theMenu = document.forms[0].elements["PresetKind?"+index]) != null; index++)
{
if (theMenu.selectedIndex == 0 )
document.forms[0].elements["PresetLocation?"+index].disabled = true;
gStationData[index] = new Object();
gStationData[index].labels = new Array();
gStationData[index].values = new Array();
gStationData[index].nameField = new Object();
gStationData[index].urlField  = new Object();		
var menuIndex;
for (menuIndex = 0; menuIndex < theMenu.options.length; menuIndex++)
{
gStationData[index].labels[menuIndex] = theMenu.options[menuIndex].innerHTML;
gStationData[index].values[menuIndex] = theMenu.options[menuIndex].value;
theURLKind = theMenu.options[menuIndex].value;
gStationData[index].nameField[theURLKind] = "";
gStationData[index].urlField[theURLKind]  = "";
}
menuIndex = theMenu.selectedIndex;
theURLKind = theMenu.options[menuIndex].value;
gStationData[index].state = theMenu.disabled;
gStationData[index].currentIndex = menuIndex;
gStationData[index].currentKind  = theURLKind;
gStationData[index].nameField[theURLKind]  = document.forms[0].elements["PresetName?"+index].value;
gStationData[index].urlField[theURLKind]  = document.forms[0].elements["PresetLocation?"  + index].value;
gStationData[index].presetNum = document.forms[0].elements["PresetNum?"+index].value;
if( (theSlot = document.getElementById("Slot"+index)) != null)
FillSlot(theSlot,index);
}
return;
}
function Restore(inMenu)
{
var index, theNameField, theURLField, theURLKind, theSelection;
index = parseInt(inMenu.name.substr(inMenu.name.indexOf('?')+1));
theNameField = document.forms[0].elements["PresetName?" + index];
theURLField = document.forms[0].elements["PresetLocation?"  + index];
theURLKind = gStationData[index].currentKind;
gStationData[index].nameField[theURLKind] = theNameField.value;
gStationData[index].urlField[theURLKind]  = theURLField.value;
theSelection = inMenu.selectedIndex;
theURLKind  = inMenu.options[theSelection].value;
gStationData[index].currentIndex = theSelection;
gStationData[index].currentKind  = theURLKind;
theNameField.value = gStationData[index].nameField[theURLKind];
theURLField.value  = gStationData[index].urlField[theURLKind];
if (theSelection == 1)
{
theURLField.disabled = false;
theURLField.focus();
}
else
{
theURLField.disabled = true;
theNameField.focus();
}
}
