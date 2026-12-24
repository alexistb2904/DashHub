-- The offsets of this page are read by assetto.py: a change here needs a new VERSION there and in manifest.ini
local VERSION = 1
local SLOTS = 256
local PERIOD, NAMES_PERIOD = 0.05, 2

local page = ac.writeMemoryMappedFile('dashhub_ac', [[
  int version;
  int tick;
  int count;
  int unused;
  int active[256];
  int position[256];
  int lap[256];
  int last[256];
  int best[256];
  int pit[256];
  float x[256];
  float z[256];
  float spot[256];
  char driver[256][48];
  char car[256][48];
]])

local sim = ac.getSim()
local wait, namesWait, count = 0, 0, 0

local function share(names)
  -- An odd number says that the page is being written
  page.tick = page.tick + 1
  count = 0
  for i = 0, SLOTS - 1 do
    local car = i < sim.carsCount and ac.getCar(i) or nil
    if car and car.isConnected and not (i > 0 and car.isHidingLabels) then
      if names or page.active[i] == 0 then
        page.driver[i] = ac.getDriverName(i) or ''
        page.car[i] = ac.getCarName(i) or ''
      end
      page.active[i] = 1
      page.position[i] = car.racePosition
      page.lap[i] = car.lapCount
      page.last[i] = car.previousLapTimeMs
      page.best[i] = car.bestLapTimeMs
      page.pit[i] = (car.isInPitlane or car.isInPit) and 1 or 0
      page.x[i] = car.position.x
      page.z[i] = car.position.z
      page.spot[i] = car.splinePosition
      count = count + 1
    else
      page.active[i] = 0
    end
  end
  page.count = count
  page.version = VERSION
  page.tick = page.tick + 1
end

function script.update(dt)
  wait, namesWait = wait - dt, namesWait - dt
  if wait > 0 then return end
  wait = PERIOD
  local names = namesWait <= 0
  if names then namesWait = NAMES_PERIOD end
  share(names)
end

function script.windowMain(dt)
  ui.text(count == 1 and 'Sharing your car with DashHub' or string.format('Sharing %d cars with DashHub', count))
end

-- A script stopped while it was writing leaves an odd number behind
page.tick = 0
ac.onRelease(function() page.version = 0 end)
