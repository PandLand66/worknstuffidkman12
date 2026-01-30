import asyncio  # <--- REQUIRED FOR WEB PORT
import os
import json
import random
import math
import pygame
from os import listdir, makedirs
from os.path import isfile, join, exists, dirname
from dataclasses import dataclass
from typing import Tuple

# --- SETUP DIRECTORY ---
# CAUTION: os.chdir breaks in the web browser. I have commented it out.
# os.chdir(os.path.dirname(os.path.abspath(__file__)))

pygame.init()
pygame.mixer.init() 
pygame.display.set_caption("Guise of the Guardian")

# --- ICON LOADING ---
try:
    icon_path = join("assets", "icon.png")
    if isfile(icon_path):
        icon_image = pygame.image.load(icon_path)
        pygame.display.set_icon(icon_image)
except Exception as e:
    print(f"Could not load icon: {e}")

# --- DISPLAY & CONSTANTS ---
GAME_WIDTH, GAME_HEIGHT = 1360, 765
FPS = 60
PLAYER_WALK_VEL = 5
PLAYER_SPRINT_VEL = 8
PLAYER_SLIDE_VEL = 12
SLIDE_FRICTION = 0.3
INV_HEIGHT = 100
INV_BG_COLOR = (50, 50, 50)
SLOT_SIZE = 80
SLOT_PADDING = 10
BLOCK_SIZE = 96 

# Colors
GOLD = (255, 215, 0)
WHITE = (255, 255, 255)
ORANGE = (255, 165, 0)
GRAY = (50, 50, 50)
DARK_BLUE = (20, 30, 40)

window = pygame.display.set_mode((GAME_WIDTH, GAME_HEIGHT), pygame.RESIZABLE)
canvas = pygame.Surface((GAME_WIDTH, GAME_HEIGHT))

# ============================================================================
# PART 0: UI ELEMENTS & NEW SYSTEMS
# ============================================================================

# --- FONT HELPER ---
def get_font(size):
    path = join("assets", "Fonts", "joystix.ttf")
    if isfile(path):
        return pygame.font.Font(path, size)
    return pygame.font.SysFont("Arial", size)

# --- SHOP SPARK PARTICLE ---
class Spark:
    """Forge sparks that fly out when Bram hits the anvil."""
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.vel_x = random.uniform(-4, 4)
        self.vel_y = random.uniform(-7, -2)
        self.life = 255  # Used for transparency (fading)
        self.size = random.randint(3, 6)

    def update(self):
        self.x += self.vel_x
        self.y += self.vel_y
        self.vel_y += 0.2  # Gravity
        self.life -= 10   # Fade out

    def draw(self, screen, offset_x, offset_y):
        if self.life > 0:
            surf = pygame.Surface((self.size, self.size))
            surf.set_alpha(self.life)
            surf.fill(ORANGE)
            # Draw relative to camera
            screen.blit(surf, (self.x - offset_x, self.y - offset_y))

# --- MASK CLASS ---
class Mask:
    def __init__(self, name, ability, weight, speed, cost, cursed=False):
        self.name = name
        self.ability = ability
        self.weight_mod = weight
        self.speed_mod = speed
        self.cost = cost
        self.is_cursed = cursed

# --- BRAM NPC CLASS ---
class BramNPC:
    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, 64, 100)
        self.masks_sold = 0
        self.catalog = {
            "herald": Mask("Winged Herald", "Glide", 0.6, 1.2, 312),
            "bastion": Mask("Iron Bastion", "Slam", 1.5, 0.8, 533),
            "liar": Mask("Gilded Liar", "Triple Jump", 0.9, 1.3, 75, True)
        }
    
    def get_dialogue(self):
        if self.masks_sold == 0:
            return "Don't mind the sparks. Pick a face that fits."
        return "Each mask carries a memory. Be careful with them."

    def draw(self, surf, offset_x, offset_y):
        # Draw Bram (Reddish Blacksmith) relative to camera
        pygame.draw.rect(surf, (120, 40, 40), (self.rect.x - offset_x, self.rect.y - offset_y, self.rect.width, self.rect.height))
        # Draw Anvil
        pygame.draw.rect(surf, (80, 80, 80), (self.rect.x - offset_x + 40, self.rect.y - offset_y + 60, 50, 40))

class SoundButton:
    def __init__(self, x, y):
        self.size = (64, 64) 
        path_on = join("assets", "Menu", "Buttons", "MusicOn.png")
        path_off = join("assets", "Menu", "Buttons", "MusicOff.png")
        
        try:
            self.img_on = pygame.transform.scale(pygame.image.load(path_on).convert_alpha(), self.size)
            self.img_off = pygame.transform.scale(pygame.image.load(path_off).convert_alpha(), self.size)
        except Exception:
            self.img_on = pygame.Surface(self.size); self.img_on.fill((0, 255, 0))
            self.img_off = pygame.Surface(self.size); self.img_off.fill((255, 0, 0))

        self.rect = self.img_on.get_rect(topright=(x, y))
        self.music_playing = True

    def draw(self, surf, mouse_pos):
        surf.blit(self.img_on if self.music_playing else self.img_off, self.rect)

    def click(self, mouse_pos):
        if self.rect.collidepoint(mouse_pos):
            self.toggle()
            return True
        return False

    def toggle(self):
        self.music_playing = not self.music_playing
        if self.music_playing: pygame.mixer.music.unpause()
        else: pygame.mixer.music.pause()

class SimpleButton:
    def __init__(self, x, y, width, height, text, action):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.action = action
        self.font = get_font(20) 

    def draw(self, surf, mouse_pos):
        color = (100, 100, 100) if self.rect.collidepoint(mouse_pos) else (50, 50, 50)
        pygame.draw.rect(surf, color, self.rect)
        pygame.draw.rect(surf, (200, 200, 200), self.rect, 2)
        txt_surf = self.font.render(self.text, True, (255, 255, 255))
        txt_rect = txt_surf.get_rect(center=self.rect.center)
        surf.blit(txt_surf, txt_rect)

    def click(self, mouse_pos):
        if self.rect.collidepoint(mouse_pos):
            self.action()
            return True
        return False

# --- UI SYSTEM (Health, Ammo, Cinders) ---
class GameUI:
    def __init__(self):
        self.font = get_font(20) 
        self.bar_width = 200
        self.bar_height = 20
        self.bar_rect = pygame.Rect(20, 20, self.bar_width, self.bar_height)
    
    def draw(self, surf, player):
        # Health Bar Background
        pygame.draw.rect(surf, (50, 50, 50), self.bar_rect)
        
        # Health Bar Foreground
        ratio = max(0, player.health / 100) 
        curr_width = self.bar_width * ratio
        curr_rect = pygame.Rect(20, 20, curr_width, self.bar_height)
        pygame.draw.rect(surf, (255, 0, 0), curr_rect)
        pygame.draw.rect(surf, (255, 255, 255), self.bar_rect, 2)
        
        # Text
        hp_text = self.font.render(f"HP: {int(player.health)}", True, (255, 255, 255))
        surf.blit(hp_text, (20, 45))
        
        # Cinders (Currency)
        cinder_text = self.font.render(f"Cinders: {player.cinders}", True, GOLD)
        surf.blit(cinder_text, (20, 75))

# --- PHYSICS PARTICLE SYSTEM ---
class Particle(pygame.sprite.Sprite):
    def __init__(self, x, y, color):
        super().__init__()
        self.image = pygame.Surface((6, 6))
        self.image.fill(color)
        self.rect = self.image.get_rect(center=(x, y))
        self.vel_x = random.uniform(-4, 4)
        self.vel_y = random.uniform(-4, 4)
        self.life = 30 # Frames
    
    def update(self):
        self.rect.x += self.vel_x
        self.rect.y += self.vel_y
        self.life -= 1
        if self.life <= 0:
            self.kill()

# --- ENEMY CLASS ---
class Enemy(pygame.sprite.Sprite):
    def __init__(self, x, y, width, height, patrol_dist=200):
        super().__init__()
        self.rect = pygame.Rect(x, y, width, height)
        self.image = pygame.Surface((width, height))
        self.image.fill((200, 50, 50)) # Red enemy
        
        self.start_x = x
        self.patrol_dist = patrol_dist
        self.direction = 1
        self.x_vel = 2
        self.y_vel = 0
        self.gravity = 1
        self.mask = pygame.mask.from_surface(self.image)
        self.armor_data = TargetData("Enemy", "Flesh", 0.01) 
        self.name = "Enemy"

    def loop(self, objects):
        # Gravity
        self.y_vel += self.gravity
        
        # Horizontal Movement (Patrol)
        if self.rect.x > self.start_x + self.patrol_dist: self.direction = -1
        elif self.rect.x < self.start_x - self.patrol_dist: self.direction = 1
        
        dx = self.x_vel * self.direction
        self.rect.x += dx
        
        # Horizontal Collision
        for obj in objects:
            if pygame.sprite.collide_rect(self, obj):
                if dx > 0: self.rect.right = obj.rect.left; self.direction = -1
                elif dx < 0: self.rect.left = obj.rect.right; self.direction = 1

        # Vertical Movement
        self.rect.y += self.y_vel
        
        # Vertical Collision (Floor)
        for obj in objects:
            if pygame.sprite.collide_rect(self, obj):
                if self.y_vel > 0:
                    self.rect.bottom = obj.rect.top
                    self.y_vel = 0
                elif self.y_vel < 0:
                    self.rect.top = obj.rect.bottom
                    self.y_vel = 0

    def draw(self, surf, offset_x, offset_y):
        surf.blit(self.image, (self.rect.x - offset_x, self.rect.y - offset_y))

# ============================================================================
# PART 1: PHYSICS BACKEND
# ============================================================================

@dataclass
class MaterialProperties:
    name: str; density: float; yield_strength: float; ultimate_strength: float
    hardness: float; spall_strength: float; color: Tuple[int, int, int]

@dataclass
class ProjectileData:
    name: str; mass: float; velocity: float; diameter: float; material: str
    angle: float = 0.0; nose_type: str = "AP"   

@dataclass
class TargetData:
    name: str; material: str; thickness: float 

@dataclass
class SimulationResult:
    kinetic_energy: float; penetration_depth: float; did_penetrate: bool
    spall_created: bool; status_message: str

class MaterialDatabase:
    _materials = {
        "Steel": MaterialProperties("RHA Steel", 7850.0, 940e6, 1100e6, 350.0, 2.5e9, (150, 150, 160)),
        "Ceramic": MaterialProperties("Alumina Ceramic", 3950.0, 2000e6, 300e6, 1500.0, 0.1e9, (240, 240, 240)),
        "Lead": MaterialProperties("Soft Lead", 11340.0, 14e6, 20e6, 5.0, 0.1e9, (80, 80, 90)),
        "Flesh": MaterialProperties("Biological", 1000.0, 1e6, 2e6, 1.0, 0.01e9, (200, 100, 100)),
        "Wood": MaterialProperties("Oak Wood", 700.0, 40e6, 50e6, 5.0, 0.05e9, (100, 50, 20)) 
    }
    @classmethod
    def get(cls, name: str) -> MaterialProperties:
        return cls._materials.get(name, cls._materials["Steel"])

def calculate_impact(projectile: ProjectileData, target: TargetData) -> SimulationResult:
    proj_mat = MaterialDatabase.get(projectile.material)
    targ_mat = MaterialDatabase.get(target.material)
    energy = 0.5 * projectile.mass * (projectile.velocity ** 2)
    volume = projectile.mass / proj_mat.density
    radius = projectile.diameter / 2
    length = volume / (math.pi * radius**2)
    density_ratio = proj_mat.density / targ_mat.density
    hydrodynamic_depth = length * math.sqrt(density_ratio)
    velocity_factor = min(1.0, projectile.velocity / 1000.0) 
    actual_depth = hydrodynamic_depth * velocity_factor * 1.5 
    did_penetrate = actual_depth > target.thickness
    msg = "PENETRATION!" if did_penetrate else "BLOCKED."
    return SimulationResult(energy, actual_depth, did_penetrate, False, msg)

# ============================================================================
# PART 2: PLATFORMER ENGINE & ASSETS
# ============================================================================

def flip(sprites):
    return [pygame.transform.flip(sprite, True, False) for sprite in sprites]

def load_sprite_sheets(dir1, dir2, width, height, direction=False):
    path = join("assets", dir1, dir2)
    images = [f for f in listdir(path) if isfile(join(path, f))]
    all_sprites = {}
    for image in images:
        sprite_sheet = pygame.image.load(join(path, image)).convert_alpha()
        sprites = []
        for i in range(sprite_sheet.get_width() // width):
            surface = pygame.Surface((width, height), pygame.SRCALPHA, 32)
            rect = pygame.Rect(i * width, 0, width, height)
            surface.blit(sprite_sheet, (0, 0), rect)
            sprites.append(pygame.transform.scale2x(surface))
        if direction:
            all_sprites[image.replace(".png", "") + "_right"] = sprites
            all_sprites[image.replace(".png", "") + "_left"] = flip(sprites)
        else:
            all_sprites[image.replace(".png", "")] = sprites
    return all_sprites

def get_texture_segment(tex_x, tex_y):
    source_size = 48 
    path = join("assets", "Terrain", "Terrain.png")
    image = pygame.image.load(path).convert_alpha()
    surface = pygame.Surface((source_size, source_size), pygame.SRCALPHA, 32)
    rect = pygame.Rect(tex_x, tex_y, source_size, source_size)
    surface.blit(image, (0, 0), rect)
    return pygame.transform.scale(surface, (BLOCK_SIZE, BLOCK_SIZE))

class Object(pygame.sprite.Sprite):
    def __init__(self, x, y, width, height, name=None):
        super().__init__()
        self.rect = pygame.Rect(x, y, width, height)
        self.image = pygame.Surface((width, height), pygame.SRCALPHA)
        self.width = width
        self.height = height
        self.name = name

    def draw(self, surf, offset_x, offset_y):
        surf.blit(self.image, (self.rect.x - offset_x, self.rect.y - offset_y))

class CustomBlock(Object):
    def __init__(self, x, y, size, tex_x, tex_y, collision=True):
        super().__init__(x, y, size, size, "custom_block")
        self.tex_x = tex_x; self.tex_y = tex_y; self.collision = collision
        self.image = get_texture_segment(tex_x, tex_y)
        if not collision:
            self.image.set_alpha(150)
            self.mask = pygame.mask.from_surface(pygame.Surface((0,0))) 
        else:
            self.mask = pygame.mask.from_surface(self.image)
            self.armor_data = TargetData("Custom Block", "Ceramic", 0.5)

class Block(CustomBlock):
    def __init__(self, x, y, size):
        super().__init__(x, y, size, 0, 0, True)
        self.name = "block"

class Box(Object):
    def __init__(self, x, y, size):
        super().__init__(x, y, size, size, "box")
        path = join("assets", "Items", "Boxes", "Box1", "Idle.png")
        if isfile(path):
            img = pygame.image.load(path).convert_alpha()
            self.image = pygame.transform.scale(img, (size, size))
        else: self.image.fill((139, 69, 19)) 
        self.mask = pygame.mask.from_surface(self.image)
        self.armor_data = TargetData("Wooden Box", "Wood", 0.1)

class Spike(Object):
    def __init__(self, x, y, size):
        super().__init__(x, y, size, size//2, "spike")
        self.rect = pygame.Rect(x, y + size//2, size, size//2)
        path = join("assets", "Traps", "Spikes", "Idle.png")
        if isfile(path):
            img = pygame.image.load(path).convert_alpha()
            self.image = pygame.transform.scale(img, (size, size//2))
        self.mask = pygame.mask.from_surface(self.image)
        self.armor_data = TargetData("Steel Spikes", "Steel", 0.05)

class Saw(Object):
    ANIMATION_DELAY = 3 # FAST SPIN
    def __init__(self, x, y, size):
        super().__init__(x, y, size, size, "saw")
        self.sprites = []
        path = join("assets", "Traps", "Saw", "On (38x38).png") 
        if not isfile(path): path = join("assets", "Traps", "Saw", "on.png")
        if isfile(path):
            sprite_sheet = pygame.image.load(path).convert_alpha()
            frame_width = 38 
            for i in range(sprite_sheet.get_width() // frame_width):
                surface = pygame.Surface((frame_width, frame_width), pygame.SRCALPHA, 32)
                rect = pygame.Rect(i * frame_width, 0, frame_width, frame_width)
                surface.blit(sprite_sheet, (0, 0), rect)
                self.sprites.append(pygame.transform.scale(surface, (size, size)))
        self.image = self.sprites[0] if self.sprites else pygame.Surface((size,size))
        self.mask = pygame.mask.from_surface(self.image)
        self.animation_count = 0
        self.armor_data = TargetData("Saw Blade", "Steel", 0.1)

    def loop(self):
        if self.sprites:
            self.animation_count += 1
            # ADDED INT() HERE
            sprite_index = int(self.animation_count // self.ANIMATION_DELAY) % len(self.sprites)
            self.image = self.sprites[sprite_index]
            self.mask = pygame.mask.from_surface(self.image)

class Fire(Object):
    ANIMATION_DELAY = 5 # FAST FLICKER
    def __init__(self, x, y, width, height):
        super().__init__(x, y, width, height, "fire")
        self.fire = load_sprite_sheets("Traps", "Fire", width, height)
        self.image = self.fire["off"][0]
        self.mask = pygame.mask.from_surface(self.image)
        self.animation_count = 0
        self.animation_name = "off"
        self.armor_data = TargetData("Fire Trap", "Steel", 0.1)
    def on(self): self.animation_name = "on"
    def off(self): self.animation_name = "off"
    def loop(self):
        sprites = self.fire[self.animation_name]
        # ADDED INT() HERE
        sprite_index = int(self.animation_count // self.ANIMATION_DELAY) % len(sprites)
        self.image = sprites[sprite_index]
        self.animation_count += 1
        self.rect = self.image.get_rect(topleft=(self.rect.x, self.rect.y))
        self.mask = pygame.mask.from_surface(self.image)
        # ADDED INT() HERE
        if int(self.animation_count // self.ANIMATION_DELAY) > len(sprites): self.animation_count = 0

# --- PLAYER ---

class Player(pygame.sprite.Sprite):
    COLOR = (255, 0, 0)
    GRAVITY = 1
    SPRITES = load_sprite_sheets("MainCharacters", "MaskDude", 32, 32, True)
    ANIMATION_DELAY = 2.5 # SMOOTH 24 FPS

    def __init__(self, x, y, width, height):
        super().__init__()
        self.rect = pygame.Rect(x, y, width, height)
        self.default_height = height
        self.crouch_height = height // 2
        self.x_vel = 0; self.y_vel = 0; self.mask = None; self.direction = "left"
        self.animation_count = 0; self.fall_count = 0; self.jump_count = 0
        self.is_sliding = False; self.is_crouching = False
        self.hit = False; self.hit_count = 0
        self.armor_data = TargetData("Body Armor", "Steel", 0.02)
        self.health = 100
        
        # --- SHOP ATTRIBUTES ---
        self.cinders = 1000
        self.equipped_mask = None 
        self.owned_masks = [] # List of owned mask objects

    def jump(self):
        if not self.is_sliding and not self.is_crouching:
            # Triple jump logic if mask equipped
            max_jumps = 3 if (self.equipped_mask and self.equipped_mask.ability == "Triple Jump") else 2
            
            if self.jump_count < max_jumps:
                self.y_vel = -self.GRAVITY * 8
                self.animation_count = 0; self.jump_count += 1
                if self.jump_count == 1: self.fall_count = 0

    def move(self, dx, dy):
        self.rect.x += dx; self.rect.y += dy

    def make_hit(self, report=""):
        self.hit = True
        self.health -= 10 
        if report: print(f"[COMBAT LOG] {report}")

    def move_left(self, vel):
        # Apply Mask Speed Mod
        speed_mult = self.equipped_mask.speed_mod if self.equipped_mask else 1.0
        self.x_vel = -(vel * speed_mult)
        if self.direction != "left": self.direction = "left"; self.animation_count = 0

    def move_right(self, vel):
        # Apply Mask Speed Mod
        speed_mult = self.equipped_mask.speed_mod if self.equipped_mask else 1.0
        self.x_vel = (vel * speed_mult)
        if self.direction != "right": self.direction = "right"; self.animation_count = 0

    def loop(self, fps):
        # Apply Mask Weight Mod (Gravity)
        weight_mult = self.equipped_mask.weight_mod if self.equipped_mask else 1.0
        self.y_vel += min(1, (self.fall_count / fps) * self.GRAVITY * weight_mult)
        
        # Mask Ability: Glide
        if self.equipped_mask and self.equipped_mask.ability == "Glide":
             if self.y_vel > 0: # If falling
                self.y_vel *= 0.8 # Slow fall
        
        if self.is_sliding:
            if self.x_vel > 0: self.x_vel -= SLIDE_FRICTION; self.x_vel = max(0, self.x_vel)
            elif self.x_vel < 0: self.x_vel += SLIDE_FRICTION; self.x_vel = min(0, self.x_vel)
            if abs(self.x_vel) < 1: self.is_sliding = False; self.x_vel = 0

        self.move(self.x_vel, self.y_vel)
        if self.hit: self.hit_count += 1
        if self.hit_count > fps * 2: self.hit = False; self.hit_count = 0
        self.fall_count += 1; self.update_sprite()

    def landed(self):
        self.fall_count = 0; self.y_vel = 0; self.jump_count = 0

    def hit_head(self):
        self.count = 0; self.y_vel *= -1

    def update_sprite(self):
        sprite_sheet = "idle"
        if self.hit: sprite_sheet = "hit"
        elif self.y_vel < 0:
            if self.jump_count == 1: sprite_sheet = "jump"
            elif self.jump_count >= 2: sprite_sheet = "double_jump"
        elif self.y_vel > self.GRAVITY * 2: sprite_sheet = "fall"
        elif self.x_vel != 0: sprite_sheet = "run"

        sprite_sheet_name = sprite_sheet + "_" + self.direction
        sprites = self.SPRITES[sprite_sheet_name]
        
        # --- FIX: ADDED INT() TO PREVENT CRASH ---
        sprite_index = int(self.animation_count // self.ANIMATION_DELAY) % len(sprites)
        
        self.sprite = sprites[sprite_index]
        self.animation_count += 1
        
        if self.is_crouching or self.is_sliding:
            current_w = self.sprite.get_width()
            current_h = self.sprite.get_height()
            self.sprite = pygame.transform.scale(self.sprite, (current_w, current_h // 2))
        
        self.mask = pygame.mask.from_surface(self.sprite)
        old_bottom = self.rect.bottom; old_x = self.rect.x
        self.rect = self.sprite.get_rect()
        self.rect.bottom = old_bottom; self.rect.x = old_x

    def draw(self, surf, offset_x, offset_y):
        surf.blit(self.sprite, (self.rect.x - offset_x, self.rect.y - offset_y))
        # Draw Equipped Mask indicator
        if self.equipped_mask:
            mask_rect = pygame.Rect(self.rect.x - offset_x + 10, self.rect.y - offset_y + 5, 10, 10)
            pygame.draw.rect(surf, WHITE, mask_rect)

class Bullet(pygame.sprite.Sprite):
    def __init__(self, x, y, direction_x):
        super().__init__()
        self.rect = pygame.Rect(x, y, 10, 5)
        self.color = (255, 255, 0)
        self.vel_x = direction_x * 20
        self.ballistics = ProjectileData("AP Round", 5.0, 800.0, 0.03, "Steel")
    def loop(self): self.rect.x += self.vel_x
    def draw(self, surf, offset_x, offset_y):
        pygame.draw.rect(surf, self.color, (self.rect.x - offset_x, self.rect.y - offset_y, 10, 5))

# --- GAME UTILS ---

def get_background(name):
    image = pygame.image.load(join("assets", "Background", name))
    _, _, width, height = image.get_rect()
    tiles = []
    for i in range(-1, GAME_WIDTH // width + 5):
        for j in range(-1, GAME_HEIGHT // height + 5):
            pos = (i * width, j * height)
            tiles.append(pos)
    return tiles, image

def handle_vertical_collision(sprite, objects, dy):
    collided_objects = []
    for obj in objects:
        if pygame.sprite.collide_mask(sprite, obj):
            if dy > 0: sprite.rect.bottom = obj.rect.top
            elif dy < 0: sprite.rect.top = obj.rect.bottom
            
            if hasattr(sprite, 'landed') and dy > 0: sprite.landed()
            if hasattr(sprite, 'hit_head') and dy < 0: sprite.hit_head()
            
            collided_objects.append(obj)
    return collided_objects

def collide(sprite, objects, dx):
    sprite.rect.x += dx
    collided_object = None
    for obj in objects:
        if pygame.sprite.collide_mask(sprite, obj): collided_object = obj; break
    sprite.rect.x -= dx
    return collided_object

def handle_move(player, objects):
    keys = pygame.key.get_pressed()
    is_sprinting = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]
    is_crouching = keys[pygame.K_DOWN] or keys[pygame.K_s]
    move_left_key = keys[pygame.K_LEFT]; move_right_key = keys[pygame.K_RIGHT]

    if is_sprinting and is_crouching and not player.is_sliding and player.x_vel != 0 and player.fall_count == 0:
        player.is_sliding = True; player.is_crouching = True
        slide_dir = -1 if player.direction == "left" else 1
        player.x_vel = slide_dir * PLAYER_SLIDE_VEL
    
    if not player.is_sliding: player.is_crouching = is_crouching

    current_speed = PLAYER_WALK_VEL
    if is_sprinting: current_speed = PLAYER_SPRINT_VEL
    if is_crouching: current_speed = PLAYER_WALK_VEL // 2 

    if player.is_sliding: pass 
    else:
        player.x_vel = 0 
        collide_left = collide(player, objects, -current_speed * 2)
        collide_right = collide(player, objects, current_speed * 2)
        if move_left_key and not collide_left: player.move_left(current_speed)
        if move_right_key and not collide_right: player.move_right(current_speed)

    vertical_collide = handle_vertical_collision(player, objects, player.y_vel)
    collide_left = collide(player, objects, -PLAYER_WALK_VEL) 
    collide_right = collide(player, objects, PLAYER_WALK_VEL)
    to_check = [collide_left, collide_right, *vertical_collide]
    for obj in to_check:
        if obj and (obj.name == "fire" or obj.name == "saw" or obj.name == "spike"):
            player.make_hit("Trap Damage")

# ============================================================================
# BLOCK BUILDER UI DRAWING
# ============================================================================
def draw_builder(surf, sheet_img, cursor_x, cursor_y, tile_size, collision_enabled):
    surf.fill((30, 30, 30))
    scale_factor = 2
    
    scaled_w = sheet_img.get_width() * scale_factor
    scaled_h = sheet_img.get_height() * scale_factor
    scaled_sheet = pygame.transform.scale(sheet_img, (scaled_w, scaled_h))
    
    sheet_x = (GAME_WIDTH - scaled_w) // 2
    sheet_y = (GAME_HEIGHT - scaled_h) // 2
    
    pygame.draw.rect(surf, (100, 100, 100), (sheet_x - 4, sheet_y - 4, scaled_w + 8, scaled_h + 8), 2)
    surf.blit(scaled_sheet, (sheet_x, sheet_y))
    
    cursor_rect_x = sheet_x + (cursor_x * tile_size * scale_factor)
    cursor_rect_y = sheet_y + (cursor_y * tile_size * scale_factor)
    cursor_w = tile_size * scale_factor
    color = (0, 255, 0) if collision_enabled else (255, 0, 0)
    pygame.draw.rect(surf, color, (cursor_rect_x, cursor_rect_y, cursor_w, cursor_w), 4)
    
    font = get_font(20) # Updated
    msg = f"BUILDER MODE | Arrows: Move | T: Collision ({'ON' if collision_enabled else 'OFF'}) | Enter: Save"
    surf.blit(font.render(msg, True, (255, 255, 255)), (10, 10))

# --- INPUT DIALOG ---
def draw_input_dialog(surf, text):
    overlay = pygame.Surface((GAME_WIDTH, GAME_HEIGHT))
    overlay.set_alpha(150)
    overlay.fill((0, 0, 0))
    surf.blit(overlay, (0, 0))
    
    rect = pygame.Rect(0, 0, 400, 150)
    rect.center = (GAME_WIDTH // 2, GAME_HEIGHT // 2)
    pygame.draw.rect(surf, (50, 50, 60), rect)
    pygame.draw.rect(surf, (200, 200, 200), rect, 2)
    
    font = get_font(24) # Updated
    title = font.render("Name Your Block:", True, (255, 255, 255))
    surf.blit(title, (rect.x + 20, rect.y + 20))
    
    input_rect = pygame.Rect(rect.x + 20, rect.y + 60, 360, 40)
    pygame.draw.rect(surf, (30, 30, 30), input_rect)
    pygame.draw.rect(surf, (150, 150, 150), input_rect, 1)
    
    txt_surf = font.render(text, True, (255, 215, 0))
    surf.blit(txt_surf, (input_rect.x + 10, input_rect.y + 8))
    
    hint = font.render("Press Enter to Confirm", True, (150, 150, 150))
    surf.blit(hint, (rect.x + 20, rect.y + 110))

# ============================================================================
# DRAWING (Main Game & UI)
# ============================================================================

def draw_inventory(surf, inventory_items, current_idx, scroll_offset):
    ui_rect = pygame.Rect(0, GAME_HEIGHT - INV_HEIGHT, GAME_WIDTH, INV_HEIGHT)
    pygame.draw.rect(surf, INV_BG_COLOR, ui_rect)
    pygame.draw.line(surf, (200, 200, 200), (0, GAME_HEIGHT - INV_HEIGHT), (GAME_WIDTH, GAME_HEIGHT - INV_HEIGHT), 2)

    start_x = 20 - scroll_offset
    for i, item in enumerate(inventory_items):
        x = start_x + i * (SLOT_SIZE + SLOT_PADDING)
        y = GAME_HEIGHT - INV_HEIGHT + (INV_HEIGHT - SLOT_SIZE) // 2
        
        if -SLOT_SIZE < x < GAME_WIDTH:
            rect = pygame.Rect(x, y, SLOT_SIZE, SLOT_SIZE)
            
            if i == current_idx:
                pygame.draw.rect(surf, (255, 215, 0), rect.inflate(6, 6), 3)
            else:
                pygame.draw.rect(surf, (100, 100, 100), rect, 1)

            if "icon" in item:
                icon = item["icon"]
                scaled_icon = pygame.transform.scale(icon, (SLOT_SIZE - 4, SLOT_SIZE - 4))
                surf.blit(scaled_icon, (x + 2, y + 2))

    font = get_font(14) # Updated
    hint = font.render("Scroll to view more", True, (150, 150, 150))
    surf.blit(hint, (GAME_WIDTH - 120, GAME_HEIGHT - 20))

# --- NEW: PLAYER MASK INVENTORY UI ---
def draw_mask_inventory(surf, player, mouse_pos):
    # Dim background
    overlay = pygame.Surface((GAME_WIDTH, GAME_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 180))
    surf.blit(overlay, (0, 0))

    # Center Box
    box_w, box_h = 600, 400
    box_x = (GAME_WIDTH - box_w) // 2
    box_y = (GAME_HEIGHT - box_h) // 2
    
    pygame.draw.rect(surf, DARK_BLUE, (box_x, box_y, box_w, box_h))
    pygame.draw.rect(surf, GOLD, (box_x, box_y, box_w, box_h), 3)

    font = get_font(24)
    title = font.render("MASK INVENTORY", True, GOLD)
    surf.blit(title, (box_x + 20, box_y + 20))

    # List items
    y_off = 80
    font_sm = get_font(20)
    
    # "Unequip" Option
    unequip_rect = pygame.Rect(box_x + 20, box_y + y_off, box_w - 40, 40)
    col = (60, 70, 80) if unequip_rect.collidepoint(mouse_pos) else (40, 50, 60)
    pygame.draw.rect(surf, col, unequip_rect)
    
    label = "No Mask"
    if player.equipped_mask is None: label += " (EQUIPPED)"
    surf.blit(font_sm.render(label, True, WHITE), (box_x + 30, box_y + y_off + 8))
    
    y_off += 50

    for i, mask in enumerate(player.owned_masks):
        item_rect = pygame.Rect(box_x + 20, box_y + y_off, box_w - 40, 40)
        col = (60, 70, 80) if item_rect.collidepoint(mouse_pos) else (40, 50, 60)
        
        # Highlight if equipped
        if player.equipped_mask == mask:
            pygame.draw.rect(surf, GOLD, item_rect, 2)
        
        pygame.draw.rect(surf, col, item_rect)
        
        name_txt = mask.name
        if player.equipped_mask == mask: name_txt += " (EQUIPPED)"
        
        surf.blit(font_sm.render(name_txt, True, WHITE), (box_x + 30, box_y + y_off + 8))
        surf.blit(font_sm.render(mask.ability, True, ORANGE), (box_x + 400, box_y + y_off + 8))
        
        y_off += 50


def draw(surf, background, bg_image, player, objects, bullets, particles, sparks, enemies, bram, offset_x, offset_y, mode, block_size, current_item_idx, inventory_items, music_btn, mouse_pos, scroll_offset, input_text, editor_camera_scale, level_name, level_buttons, game_ui, shop_open, inventory_open):
    # Scale background based on editor zoom
    bg_width = bg_image.get_width()
    bg_height = bg_image.get_height()
    
    start_x = - (offset_x % bg_width)
    start_y = - (offset_y % bg_height)
    
    for x in range(start_x, GAME_WIDTH, bg_width):
        for y in range(start_y, GAME_HEIGHT, bg_height): surf.blit(bg_image, (x, y))

    # --- DRAW OBJECTS (With potential Zoom) ---
    for obj in objects: 
        if mode == "editor":
            screen_x = int((obj.rect.x - offset_x) * editor_camera_scale + GAME_WIDTH/2)
            screen_y = int((obj.rect.y - offset_y) * editor_camera_scale + GAME_HEIGHT/2)
            scaled_size = int(block_size * editor_camera_scale)
            if -scaled_size < screen_x < GAME_WIDTH and -scaled_size < screen_y < GAME_HEIGHT:
                 scaled_img = pygame.transform.scale(obj.image, (scaled_size, scaled_size))
                 surf.blit(scaled_img, (screen_x, screen_y))
        else:
            obj.draw(surf, offset_x, offset_y)

    # Draw Bram
    bram.draw(surf, offset_x, offset_y)

    for bullet in bullets: bullet.draw(surf, offset_x, offset_y)
    
    # Physics particles
    for p in particles: surf.blit(p.image, (p.rect.x - offset_x, p.rect.y - offset_y))
    # Shop Sparks
    for s in sparks: s.draw(surf, offset_x, offset_y)

    for enemy in enemies:
        if mode == "editor":
            screen_x = int((enemy.rect.x - offset_x) * editor_camera_scale + GAME_WIDTH/2)
            screen_y = int((enemy.rect.y - offset_y) * editor_camera_scale + GAME_HEIGHT/2)
            scaled_w = int(enemy.rect.width * editor_camera_scale)
            scaled_h = int(enemy.rect.height * editor_camera_scale)
            scaled_img = pygame.transform.scale(enemy.image, (scaled_w, scaled_h))
            surf.blit(scaled_img, (screen_x, screen_y))
        else:
            enemy.draw(surf, offset_x, offset_y)

    # Draw Player
    if mode == "editor":
        screen_x = int((player.rect.x - offset_x) * editor_camera_scale + GAME_WIDTH/2)
        screen_y = int((player.rect.y - offset_y) * editor_camera_scale + GAME_HEIGHT/2)
        scaled_w = int(player.rect.width * editor_camera_scale)
        scaled_h = int(player.rect.height * editor_camera_scale)
        scaled_p = pygame.transform.scale(player.sprite, (scaled_w, scaled_h))
        surf.blit(scaled_p, (screen_x, screen_y))
    else:
        player.draw(surf, offset_x, offset_y)
        
    music_btn.draw(surf, mouse_pos)
    
    # --- UI LAYERS ---
    font = get_font(16) 
    
    if inventory_open:
        draw_mask_inventory(surf, player, mouse_pos)

    elif shop_open:
        # Dim background
        overlay = pygame.Surface((GAME_WIDTH, GAME_HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        surf.blit(overlay, (0, 0))

        # Draw Shop Box
        pygame.draw.rect(surf, (20, 20, 20), (100, 50, 600, 450))
        shop_font = get_font(20)
        surf.blit(shop_font.render(bram.get_dialogue(), True, GOLD), (150, 80))
        surf.blit(shop_font.render(f"Cinders: {player.cinders}", True, WHITE), (150, 110))

        y_start = 150
        for key, mask in bram.catalog.items():
            item_rect = pygame.Rect(150, y_start, 500, 40)
            color = (80, 80, 80) if item_rect.collidepoint(mouse_pos) else GRAY
            pygame.draw.rect(surf, color, item_rect)
            
            # Indicate if owned
            owned_txt = ""
            if mask in player.owned_masks: owned_txt = " [OWNED]"
            
            surf.blit(shop_font.render(f"{mask.name} - {mask.cost}C ({mask.ability}){owned_txt}", True, WHITE), (170, y_start + 8))
            y_start += 50
    
    elif mode == "play":
        game_ui.draw(surf, player)
        text = font.render("Sprint: Shift | Crouch: Down | TAB: Modes | E: Shop | I: Inventory", True, (255, 255, 255))
        surf.blit(text, (10, 120))
        
        if player.rect.colliderect(bram.rect):
             surf.blit(font.render("[E] Talk to Bram", True, WHITE), (bram.rect.x - offset_x - 20, bram.rect.y - offset_y - 30))

    if mode == "editor":
        draw_inventory(surf, inventory_items, current_item_idx, scroll_offset)
        pygame.draw.rect(surf, (0,0,0), (0, 0, GAME_WIDTH, 40))
        font = get_font(20) # Updated
        text_controls = font.render(f"WASD: Move Cam | -/=: Zoom ({editor_camera_scale:.1f}x) | Drag: Paint | L: Level ({level_name}) | R: Reset", True, (255, 255, 255))
        surf.blit(text_controls, (10, 10))
        
        sel_name = inventory_items[current_item_idx]["name"]
        text_inv = font.render(f"SELECTED: {sel_name}", True, (255, 215, 0)) 
        surf.blit(text_inv, (GAME_WIDTH - 350, 10))

        level_txt = font.render(level_name, True, (255, 215, 0))
        surf.blit(level_txt, (GAME_WIDTH - 550, 10))
        for btn in level_buttons:
            btn.draw(surf, mouse_pos)
        
    elif mode == "input":
        draw_input_dialog(surf, input_text)

# ============================================================================
# MAIN LOOP
# ============================================================================

# ASYNC MAIN FOR WEB PORT
async def main(window):
    clock = pygame.time.Clock()
    background, bg_image = get_background("Blue.png")
    block_size = 96 
    texture_size = 48 

    try:
        music_path = join("assets", "Music", "MainTheme.flac")
        pygame.mixer.music.load(music_path)
        pygame.mixer.music.set_volume(0.3)
        pygame.mixer.music.play(-1) 
    except Exception as e: print(f"Could not load music: {e}")

    music_btn = SoundButton(GAME_WIDTH - 10, 10)
    player = Player(100, 100, 50, 50)
    game_ui = GameUI()
    fire = Fire(100, GAME_HEIGHT - BLOCK_SIZE - 64, 16, 32); fire.on()
    
    # --- SPAWN BRAM ---
    bram = BramNPC(400, 600) # Place him on the floor
    shop_open = False
    inventory_open = False
    
    # --- LEVEL MANAGEMENT ---
    LEVELS_DIR = join("assets", "Data", "Levels")
    if not exists(LEVELS_DIR): makedirs(LEVELS_DIR)
    
    current_level_idx = 1
    
    # Entities Lists
    particles = []
    sparks = [] # For the shop
    enemies = []
    
    # Helper to add enemies from level data if needed
    def spawn_entities(obj_list):
        # Clear existing enemies when loading level
        enemies.clear()
        # Just a test enemy for now
        enemies.append(Enemy(800, 400, 48, 48, patrol_dist=300))

    def save_level(level_idx, current_objects):
        level_file = join(LEVELS_DIR, f"Level{level_idx}.json")
        data = []
        for obj in current_objects:
            item_data = {
                "type": "CustomBlock" if isinstance(obj, CustomBlock) and obj.name == "custom_block" else type(obj).__name__,
                "x": obj.rect.x,
                "y": obj.rect.y,
            }
            if isinstance(obj, CustomBlock):
                item_data["tex_x"] = obj.tex_x
                item_data["tex_y"] = obj.tex_y
                item_data["collision"] = obj.collision
            data.append(item_data)
        with open(level_file, "w") as f: json.dump(data, f, indent=4)
        print(f"Saved Level {level_idx}")

    def load_level(level_idx):
        level_file = join(LEVELS_DIR, f"Level{level_idx}.json")
        loaded_objects = []
        if exists(level_file):
            with open(level_file, "r") as f:
                data = json.load(f)
                for item in data:
                    if item["type"] == "Block": loaded_objects.append(Block(item["x"], item["y"], BLOCK_SIZE))
                    elif item["type"] == "Box": loaded_objects.append(Box(item["x"], item["y"], BLOCK_SIZE))
                    elif item["type"] == "Spike": loaded_objects.append(Spike(item["x"], item["y"], BLOCK_SIZE))
                    elif item["type"] == "Saw": loaded_objects.append(Saw(item["x"], item["y"], BLOCK_SIZE))
                    elif item["type"] == "CustomBlock": loaded_objects.append(CustomBlock(item["x"], item["y"], BLOCK_SIZE, item["tex_x"], item["tex_y"], item["collision"]))
            print(f"Loaded Level {level_idx}")
        else:
            if level_idx == 1:
                return [Block(i * 96, 672, 96) for i in range(-5, 30)] # Simple floor fallback
            return []
        
        spawn_entities(loaded_objects)
        return loaded_objects

    objects = load_level(current_level_idx)
    bullets = []
    
    # --- CAMERA VARIABLES ---
    play_offset_x = 0; play_offset_y = 0
    editor_cam_x = 0; editor_cam_y = 0; editor_scale = 1.0
    mode = "play" 

    # --- FILE HANDLING: LOAD CUSTOM BLOCKS ---
    CUSTOM_BLOCKS_FILE = join("assets", "Data", "custom_blocks.json")
    def get_icon(cls, args={}): return cls(0, 0, BLOCK_SIZE, **args).image

    inventory_items = [
        {"name": "Standard Block", "class": Block, "args": {}, "icon": get_icon(Block)},
        {"name": "Box", "class": Box, "args": {}, "icon": get_icon(Box)},
        {"name": "Spike", "class": Spike, "args": {}, "icon": get_icon(Spike)},
        {"name": "Saw", "class": Saw, "args": {}, "icon": get_icon(Saw)}
    ]

    if exists(CUSTOM_BLOCKS_FILE):
        try:
            with open(CUSTOM_BLOCKS_FILE, "r") as f:
                saved_blocks = json.load(f)
                for block_data in saved_blocks:
                    block_data["class"] = CustomBlock
                    block_data["icon"] = get_icon(CustomBlock, block_data["args"])
                    inventory_items.append(block_data)
        except Exception as e: print(f"Error loading custom blocks: {e}")

    current_item_idx = 0 
    inv_scroll = 0

    # --- BUILDER VARS ---
    terrain_sheet = pygame.image.load(join("assets", "Terrain", "Terrain.png")).convert_alpha()
    sheet_w = terrain_sheet.get_width(); sheet_h = terrain_sheet.get_height()
    max_cols = (sheet_w // texture_size) - 1; max_rows = (sheet_h // texture_size) - 1
    builder_cursor_x = 0; builder_cursor_y = 0; builder_collision = True
    input_text = "" 

    # --- UI BUTTONS (LEVEL CONTROL) ---
    def prev_level():
        nonlocal current_level_idx, objects
        save_level(current_level_idx, objects)
        current_level_idx = max(1, current_level_idx - 1)
        objects = load_level(current_level_idx)

    def next_level():
        nonlocal current_level_idx, objects
        save_level(current_level_idx, objects)
        current_level_idx += 1
        objects = load_level(current_level_idx)

    btn_prev = SimpleButton(GAME_WIDTH - 600, 5, 40, 30, "<", prev_level)
    btn_next = SimpleButton(GAME_WIDTH - 400, 5, 40, 30, ">", next_level)
    level_buttons = [btn_prev, btn_next]

    is_fullscreen = False
    run = True
    
    while run:
        clock.tick(FPS)
        window_width, window_height = window.get_size()
        scale = min(window_width / GAME_WIDTH, window_height / GAME_HEIGHT)
        draw_w = int(GAME_WIDTH * scale); draw_h = int(GAME_HEIGHT * scale)
        draw_x = (window_width - draw_w) // 2; draw_y = (window_height - draw_h) // 2
        raw_mx, raw_my = pygame.mouse.get_pos()
        game_mx = int((raw_mx - draw_x) / scale); game_my = int((raw_my - draw_y) / scale)
        
        if mode == "play": current_offset_x = play_offset_x; current_offset_y = play_offset_y
        else: current_offset_x = editor_cam_x; current_offset_y = editor_cam_y

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                save_level(current_level_idx, objects); run = False; break

            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    if music_btn.click((game_mx, game_my)): continue
                    if mode == "editor":
                        clicked_ui = False
                        for btn in level_buttons:
                            if btn.click((game_mx, game_my)): clicked_ui = True
                        if clicked_ui: continue
                    
                    # --- INVENTORY CLICK LOGIC ---
                    if inventory_open:
                         # Center Box calculation (copy from draw function)
                        box_w, box_h = 600, 400
                        box_x = (GAME_WIDTH - box_w) // 2
                        box_y = (GAME_HEIGHT - box_h) // 2
                        y_off = 80
                        
                        # Check "Unequip"
                        unequip_rect = pygame.Rect(box_x + 20, box_y + y_off, box_w - 40, 40)
                        if unequip_rect.collidepoint((game_mx, game_my)):
                            player.equipped_mask = None
                        
                        y_off += 50
                        # Check Masks
                        for mask in player.owned_masks:
                            item_rect = pygame.Rect(box_x + 20, box_y + y_off, box_w - 40, 40)
                            if item_rect.collidepoint((game_mx, game_my)):
                                player.equipped_mask = mask
                            y_off += 50
                        continue

                    # --- SHOP CLICK LOGIC ---
                    if shop_open:
                        y_start = 150
                        for key, mask in bram.catalog.items():
                            item_rect = pygame.Rect(150, y_start, 500, 40)
                            if item_rect.collidepoint((game_mx, game_my)):
                                # Buy if affordable AND not already owned
                                if player.cinders >= mask.cost and mask not in player.owned_masks:
                                    player.cinders -= mask.cost
                                    player.owned_masks.append(mask)
                                    player.equipped_mask = mask
                                    bram.masks_sold += 1
                                    # Trigger sparks!
                                    for _ in range(15):
                                        sparks.append(Spark(bram.rect.centerx, bram.rect.centery))
                                elif mask in player.owned_masks:
                                    # Just equip if already owned
                                    player.equipped_mask = mask
                            y_start += 50
                        continue # Don't process other clicks if shop is open

                    # --- SHOOTING LOGIC (Left Click) ---
                    if mode == "play" and not shop_open and not inventory_open:
                         direction = 1 if player.direction == "right" else -1
                         bullets.append(Bullet(player.rect.centerx, player.rect.centery, direction))


            if event.type == pygame.MOUSEWHEEL and mode == "editor":
                inv_scroll -= event.y * 30 
                max_scroll = max(0, len(inventory_items) * (SLOT_SIZE + SLOT_PADDING) - GAME_WIDTH + 40)
                inv_scroll = max(0, min(inv_scroll, max_scroll))

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_F11:
                    is_fullscreen = not is_fullscreen
                    window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN) if is_fullscreen else pygame.display.set_mode((GAME_WIDTH, GAME_HEIGHT), pygame.RESIZABLE)

                if mode == "input":
                    if event.key == pygame.K_RETURN:
                        name = input_text if input_text else f"Custom ({builder_cursor_x},{builder_cursor_y})"
                        tex_x = builder_cursor_x * texture_size; tex_y = builder_cursor_y * texture_size
                        args = {"tex_x": tex_x, "tex_y": tex_y, "collision": builder_collision}
                        new_item = {"name": name, "class": CustomBlock, "args": args, "icon": get_icon(CustomBlock, args)}
                        inventory_items.append(new_item)
                        data_dir = join("assets", "Data")
                        if not exists(data_dir): makedirs(data_dir)
                        save_list = []
                        for item in inventory_items[4:]:
                            save_item = { "name": item["name"], "args": item["args"] }
                            save_list.append(save_item)
                        with open(CUSTOM_BLOCKS_FILE, "w") as f: json.dump(save_list, f, indent=4)
                        input_text = ""; mode = "editor"
                    elif event.key == pygame.K_BACKSPACE: input_text = input_text[:-1]
                    else: 
                        if len(input_text) < 20: input_text += event.unicode
                    continue 

                if event.key == pygame.K_TAB:
                    if mode == "play": 
                        mode = "editor"
                        shop_open = False # Close shop when switching modes
                        inventory_open = False
                        editor_cam_x = play_offset_x; editor_cam_y = play_offset_y; editor_scale = 1.0
                    elif mode == "editor": mode = "builder"
                    else: mode = "play"
                
                # --- INTERACTION KEY ---
                if event.key == pygame.K_e and mode == "play":
                    if player.rect.colliderect(bram.rect):
                        shop_open = not shop_open
                        inventory_open = False # Close inv if opening shop

                # --- INVENTORY KEY ---
                if event.key == pygame.K_i and mode == "play":
                    inventory_open = not inventory_open
                    shop_open = False # Close shop if opening inv

                if mode == "play" and not shop_open and not inventory_open:
                    if event.key == pygame.K_SPACE and player.jump_count < 2: player.jump()
                    if event.key == pygame.K_r: player.rect.x, player.rect.y = 100, 100; player.x_vel = 0; player.y_vel = 0

                if mode == "editor":
                    if event.key == pygame.K_MINUS: editor_scale = max(0.5, editor_scale - 0.1)
                    if event.key == pygame.K_EQUALS: editor_scale = min(2.0, editor_scale + 0.1)
                    if event.key == pygame.K_r: editor_cam_x = play_offset_x; editor_cam_y = play_offset_y; editor_scale = 1.0
                    if event.key == pygame.K_l: next_level()
                    if event.key == pygame.K_k: prev_level()

                if mode == "builder":
                    if event.key == pygame.K_RIGHT: builder_cursor_x += 1
                    if event.key == pygame.K_LEFT: builder_cursor_x -= 1
                    if event.key == pygame.K_DOWN: builder_cursor_y += 1
                    if event.key == pygame.K_UP: builder_cursor_y -= 1
                    builder_cursor_x = max(0, min(builder_cursor_x, max_cols))
                    builder_cursor_y = max(0, min(builder_cursor_y, max_rows))
                    if event.key == pygame.K_t: builder_collision = not builder_collision
                    if event.key == pygame.K_RETURN: mode = "input" 

            if mode == "editor" and event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1: 
                    if game_my > GAME_HEIGHT - INV_HEIGHT:
                        rel_x = game_mx - (20 - inv_scroll)
                        clicked_idx = int(rel_x // (SLOT_SIZE + SLOT_PADDING))
                        if 0 <= clicked_idx < len(inventory_items): current_item_idx = clicked_idx

        keys = pygame.key.get_pressed()
        mouse_buttons = pygame.mouse.get_pressed()

        if mode == "editor":
            cam_speed = 10 / editor_scale
            if keys[pygame.K_LEFT] or keys[pygame.K_a]: editor_cam_x -= cam_speed
            if keys[pygame.K_RIGHT] or keys[pygame.K_d]: editor_cam_x += cam_speed
            if keys[pygame.K_UP] or keys[pygame.K_w]: editor_cam_y -= cam_speed
            if keys[pygame.K_DOWN] or keys[pygame.K_s]: editor_cam_y += cam_speed

            if game_my < GAME_HEIGHT - INV_HEIGHT and game_my > 40: 
                center_x = GAME_WIDTH / 2; center_y = GAME_HEIGHT / 2
                world_x = ((game_mx - center_x) / editor_scale) + editor_cam_x
                world_y = ((game_my - center_y) / editor_scale) + editor_cam_y
                snapped_x = math.floor(world_x / BLOCK_SIZE) * BLOCK_SIZE
                snapped_y = math.floor(world_y / BLOCK_SIZE) * BLOCK_SIZE
                
                if mouse_buttons[0]: 
                    overlap = False
                    for obj in objects:
                        if obj.rect.x == snapped_x and obj.rect.y == snapped_y: overlap = True
                    if not overlap:
                        item_data = inventory_items[current_item_idx]
                        ItemClass = item_data["class"]
                        extra_args = item_data["args"]
                        new_obj = ItemClass(snapped_x, snapped_y, BLOCK_SIZE, **extra_args)
                        if not pygame.sprite.collide_rect(new_obj, player): objects.append(new_obj)
                            
                elif mouse_buttons[2]: 
                    for obj in objects:
                        if obj.rect.collidepoint(world_x, world_y): objects.remove(obj); break
        
        if mode != "builder" and mode != "input":
            fire.loop()
            for obj in objects:
                if isinstance(obj, Saw): obj.loop() 
            
            # --- UPDATE PARTICLES ---
            for p in particles[:]:
                p.update()
            
            # --- UPDATE SHOP SPARKS ---
            for s in sparks[:]:
                s.update()
                if s.life <= 0: sparks.remove(s)
            
            # --- UPDATE ENEMIES ---
            for enemy in enemies:
                enemy.loop(objects)

            for bullet in bullets[:]:
                bullet.loop()
                for obj in objects:
                    if pygame.sprite.collide_rect(bullet, obj):
                        if hasattr(obj, "armor_data"):
                            calculate_impact(bullet.ballistics, obj.armor_data)
                            # Spawn Particles on impact
                            for _ in range(5): particles.append(Particle(bullet.rect.x, bullet.rect.y, (150, 150, 150)))
                        bullets.remove(bullet); break
                for enemy in enemies:
                    if pygame.sprite.collide_rect(bullet, enemy):
                        # Spawn Blood Particles
                        for _ in range(8): particles.append(Particle(bullet.rect.x, bullet.rect.y, (200, 0, 0)))
                        enemies.remove(enemy)
                        if bullet in bullets: bullets.remove(bullet)
                        break

                if abs(bullet.rect.x - player.rect.x) > 2000: 
                    if bullet in bullets: bullets.remove(bullet)

            if mode == "play":
                if not shop_open and not inventory_open:
                    player.loop(FPS)
                    handle_move(player, objects)
                
                target_offset_x = player.rect.centerx - GAME_WIDTH // 2
                target_offset_y = player.rect.centery - GAME_HEIGHT // 2
                play_offset_x += (target_offset_x - play_offset_x) * 0.1
                play_offset_y += (target_offset_y - play_offset_y) * 0.1
                render_offset_x = int(play_offset_x); render_offset_y = int(play_offset_y)
            else:
                render_offset_x = int(editor_cam_x); render_offset_y = int(editor_cam_y)

            draw(canvas, background, bg_image, player, objects, bullets, particles, sparks, enemies, bram, render_offset_x, render_offset_y, mode, BLOCK_SIZE, current_item_idx, inventory_items, music_btn, (game_mx, game_my), inv_scroll, input_text, editor_scale, f"Level {current_level_idx}", level_buttons, game_ui, shop_open, inventory_open)

            if mode == "editor" and game_my < GAME_HEIGHT - INV_HEIGHT and game_my > 40:
                center_x = GAME_WIDTH / 2; center_y = GAME_HEIGHT / 2
                world_x = ((game_mx - center_x) / editor_scale) + editor_cam_x
                world_y = ((game_my - center_y) / editor_scale) + editor_cam_y
                snapped_x = math.floor(world_x / BLOCK_SIZE) * BLOCK_SIZE
                snapped_y = math.floor(world_y / BLOCK_SIZE) * BLOCK_SIZE
                ghost_draw_x = int((snapped_x - editor_cam_x) * editor_scale + center_x)
                ghost_draw_y = int((snapped_y - editor_cam_y) * editor_scale + center_y)
                ghost_size = int(BLOCK_SIZE * editor_scale)
                pygame.draw.rect(canvas, (255, 255, 255), (ghost_draw_x, ghost_draw_y, ghost_size, ghost_size), 2)

        elif mode == "builder":
            draw_builder(canvas, terrain_sheet, builder_cursor_x, builder_cursor_y, texture_size, builder_collision)
        elif mode == "input":
            draw_builder(canvas, terrain_sheet, builder_cursor_x, builder_cursor_y, texture_size, builder_collision)
            draw_input_dialog(canvas, input_text)

        window.fill((0, 0, 0))
        scaled_surface = pygame.transform.scale(canvas, (draw_w, draw_h))
        window.blit(scaled_surface, (draw_x, draw_y))
        pygame.display.update()

        # CRITICAL ADDITION FOR WEB:
        # Yield control to the browser to prevent crashing
        await asyncio.sleep(0) 

    pygame.quit()
    # quit() # Removed for web compatibility

if __name__ == "__main__":
    asyncio.run(main(window))