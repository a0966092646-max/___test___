## 建立日期

2026-12-01

## 重點摘要

> 在此填寫本筆記的核心重點（1–5 條）

---

# Python 類別（Class）與物件導向程式設計講義

這份講義專為 Python 學習者設計，從「為什麼需要類別」開始，逐步帶你掌握 `class` 的基礎語法、`self` 與 `__init__`、屬性與方法分類、物件導向三大特性（封裝、繼承、多型），以及常用特殊方法與 `@dataclass`。

## 課程地圖

```mermaid
flowchart LR
    S1["1. 認識類別與物件<br/>設計圖 vs 實體"] --> S2["2. 基礎語法<br/>__init__ 與 self"]
    S2 --> S3["3. 屬性與方法<br/>實例 / 類別 / 靜態"]
    S3 --> S4["4. 物件導向三大特性<br/>封裝、繼承、多型"]
    S4 --> S5["5. 特殊方法與進階<br/>__str__、__repr__、dataclass"]
    S5 --> S6["6. 實戰與練習<br/>綜合範例與課堂作業"]
```

---

## 1. 為什麼需要類別（Class）？

在還沒學類別之前，如果我們想管理學生的成績，可能會用字典（`dict`）搭配函式來寫：

```python
student1 = {"name": "小明", "score": 85}
student2 = {"name": "小華", "score": 92}


def print_status(student):
    status = "及格" if student["score"] >= 60 else "不及格"
    print(f"{student['name']}：{student['score']} 分（{status}）")


print_status(student1)
print_status(student2)
```

當資料結構越來越複雜時，這種寫法會遇到幾個問題：
- **資料和函式是分開的**：容易忘記哪個函式對應哪種字典格式。
- **缺乏規範**：不小心打錯鍵名（例如 `"scroe"`）時，執行時才會發生 `KeyError`。
- **難以擴充**：想為不同角色加上各自的行為時，程式碼會充斥大量 `if / elif`。

### 類別（Class）vs 物件（Object / Instance）

使用**物件導向程式設計（OOP, Object-Oriented Programming）**，可以把「資料（屬性）」和「操作資料的函式（方法）」包裝在一起：

- **類別（Class）**：就像「汽車設計圖」或「餅乾模具」，定義了這個東西應該有哪些資料與功能。
- **物件／實例（Object / Instance）**：依照設計圖實際製造出來的「每一台車」或「每一塊餅乾」，彼此擁有獨立的資料。

---

## 2. 定義第一個類別：`__init__` 與 `self`

在 Python 中，使用 `class` 關鍵字來定義類別。依照 PEP 8 慣例，**類別名稱使用大駝峰命名法（PascalCase）**，例如 `Student`、`BankAccount`。

```python
class Student:
    def __init__(self, name, score):
        self.name = name    # 設定實例屬性 name
        self.score = score  # 設定實例屬性 score

    def introduce(self):
        print(f"大家好，我是 {self.name}，這次考了 {self.score} 分。")


# 依照 Student 設計圖建立兩個獨立的物件（實例）
s1 = Student("小明", 85)
s2 = Student("小華", 92)

print(s1.name)   # 輸出：小明
s1.introduce()   # 輸出：大家好，我是小明，這次考了 85 分。
s2.introduce()   # 輸出：大家好，我是小華，這次考了 92 分。
```

### 核心概念解析

1. **`__init__(self, ...)`（初始化方法 / 建構子）**
   - 當你呼叫 `Student("小明", 85)` 時，Python 會自動建立一個新物件，並接著呼叫 `__init__` 來替這個物件設定初始資料。
   - 前後各有兩條底線，讀作「dunder init」（double underscore init）。
2. **`self` 代表「物件自己」**
   - 當執行 `s1.introduce()` 時，Python 在背後其實是把 `s1` 自動傳進第一個參數 `self`。
   - 透過 `self.name`，方法才能讀取或修改「呼叫這個方法的那一個物件」自己的屬性，而不會跟 `s2` 混在一起。
   - `self` 在定義方法時**必須寫在第一個參數**，但在呼叫時**不需要手動傳入**。

---

## 3. 屬性與方法的分類

### 3.1 實例屬性 vs 類別屬性

- **實例屬性（Instance Attribute）**：定義在 `self.xxx` 上，每個物件各自擁有一份，彼此互不影響。
- **類別屬性（Class Attribute）**：直接寫在 `class` 區塊內、所有實例共同分享的資料。

```python
class Dog:
    species = "犬科"  # 類別屬性：所有狗共享

    def __init__(self, name):
        self.name = name  # 實例屬性：每隻狗各自的名字


d1 = Dog("小白")
d2 = Dog("阿黃")

print(d1.name, d1.species)  # 輸出：小白 犬科
print(d2.name, d2.species)  # 輸出：阿黃 犬科
```

> [!WARNING]
> **新手常見陷阱：不要把「可變物件（如 `list`、`dict`）」當作類別屬性來存放個人資料！**
> 否則所有物件都會共用同一個串列，改一個就全部跟著改。應該在 `__init__` 裡用 `self.tricks = []` 初始化。

### 3.2 三種常見方法比較

| 方法類型 | 裝飾器 | 第一個參數 | 適用情境 |
| :--- | :--- | :--- | :--- |
| **實例方法** | 無 | `self`（實例本身） | 需要讀取或修改個別物件的屬性 |
| **類別方法** | `@classmethod` | `cls`（類別本身） | 存取類別屬性，或提供「替代建構方式」（工廠方法） |
| **靜態方法** | `@staticmethod` | 無固定參數 | 邏輯上屬於這個類別，但不需要存取 `self` 或 `cls` 的工具函式 |

```python
class Pizza:
    tax_rate = 0.05  # 類別屬性

    def __init__(self, toppings, price):
        self.toppings = toppings
        self.price = price

    # 1. 實例方法：計算含稅價格（需要用到 self.price）
    def final_price(self):
        return round(self.price * (1 + self.tax_rate))

    # 2. 類別方法：提供另一種快速建立 Pizza 的方式
    @classmethod
    def margherita(cls):
        return cls(["起司", "番茄", "羅勒"], 280)

    # 3. 靜態方法：單純做尺寸檢查，不需要實例或類別資料
    @staticmethod
    def is_valid_size(inches):
        return inches in (6, 9, 12)


p1 = Pizza(["鳳梨", "火腿"], 320)
p2 = Pizza.margherita()

print(p1.final_price())       # 輸出：336
print(p2.toppings)            # 輸出：['起司', '番茄', '羅勒']
print(Pizza.is_valid_size(9)) # 輸出：True
```

---

## 4. 物件導向三大特性

### 4.1 封裝（Encapsulation）

封裝的核心精神是**保護內部資料不被隨意亂改**，並只對外提供安全的操作介面。

在 Python 中，沒有像 Java/C++ 那樣嚴格的 `private` 關鍵字，而是採用**命名慣例**搭配 **`@property` 裝飾器**：

- `name`：公開屬性（Public），外部可直接存取。
- `_balance`：受保護慣例（Protected），單底線開頭，提醒開發者「這是內部資料，請不要在外部直接修改」。
- `__pin`：私有屬性名稱修飾（Name Mangling），雙底線開頭，Python 會將名稱改寫為 `_類別名__pin`，避免子類別意外覆寫或外部誤觸。

#### 使用 `@property` 加上資料驗證

```python
class BankAccount:
    def __init__(self, owner, balance=0):
        self.owner = owner
        self._balance = 0
        self.balance = balance  # 透過 setter 進行初始驗證

    @property
    def balance(self):
        """讀取餘額（Getter）"""
        return self._balance

    @balance.setter
    def balance(self, value):
        """設定餘額（Setter），加入檢查邏輯"""
        if value < 0:
            raise ValueError("餘額不能為負數！")
        self._balance = value

    def deposit(self, amount):
        if amount <= 0:
            raise ValueError("存款金額必須大於 0")
        self._balance += amount


acc = BankAccount("小美", 1000)
print(acc.balance)   # 輸出：1000（像讀取一般屬性一樣使用）
acc.deposit(500)
print(acc.balance)   # 輸出：1500
# acc.balance = -200 # 會觸發 ValueError: 餘額不能為負數！
```

### 4.2 繼承（Inheritance）

繼承可以讓「子類別（Subclass）」重複使用「父類別（Parent Class / Superclass）」的屬性與方法，並在此基礎上擴充或修改行為。

```python
class Animal:
    def __init__(self, name):
        self.name = name

    def speak(self):
        print(f"{self.name} 發出了聲音。")


class Cat(Animal):  # Cat 繼承自 Animal
    def __init__(self, name, color):
        super().__init__(name)  # 呼叫父類別的 __init__ 初始化 name
        self.color = color

    # 覆寫（Override）父類別的方法
    def speak(self):
        print(f"{self.name}（{self.color}）：喵～")


class Bird(Animal):
    def speak(self):
        print(f"{self.name}：啾啾！")


cat = Cat("橘子", "橘色")
bird = Bird("小麻")

cat.speak()   # 輸出：橘子（橘色）：喵～
bird.speak()  # 輸出：小麻：啾啾！
```

#### 實用的內建檢查函式
- `isinstance(cat, Cat)` → `True`
- `isinstance(cat, Animal)` → `True`（子類別實例也屬於父類別）
- `issubclass(Cat, Animal)` → `True`

### 4.3 多型（Polymorphism）

多型是指**「不同類別的物件，對同一個方法名稱做出各自的回應」**。在 Python 中，只要物件具備相同的方法名稱就能一起操作（俗稱**鴨子型別 Duck Typing**：「只要走起來像鴨子、叫起來像鴨子，它就是鴨子」）。

```python
def make_them_speak(animals):
    for animal in animals:
        animal.speak()  # 不需要判斷是貓還是鳥，直接呼叫 speak()


zoo = [Cat("豆豆", "三花"), Bird("波波")]
make_them_speak(zoo)
```

---

## 5. 常用特殊方法（Magic Methods）與 `@dataclass`

### 5.1 讓物件更好印、更好比較

若沒有定義 `__str__`，直接 `print(物件)` 時只會看到 `<__main__.Book object at 0x...>` 這類記憶體位址資訊。

| 方法 | 觸發時機 | 用途 |
| :--- | :--- | :--- |
| `__str__(self)` | `print(obj)`、`str(obj)` | 回傳給「使用者」看的友善文字 |
| `__repr__(self)` | 互動式環境、`repr(obj)`、串列內印出 | 回傳給「開發者」除錯用的明確資訊 |
| `__len__(self)` | `len(obj)` | 自訂物件的長度或數量 |
| `__eq__(self, other)` | `obj1 == obj2` | 自訂兩個物件「什麼情況算相等」 |

```python
class Book:
    def __init__(self, title, pages):
        self.title = title
        self.pages = pages

    def __str__(self):
        return f"《{self.title}》（共 {self.pages} 頁）"

    def __repr__(self):
        return f"Book(title={self.title!r}, pages={self.pages!r})"

    def __len__(self):
        return self.pages

    def __eq__(self, other):
        if not isinstance(other, Book):
            return NotImplemented
        return self.title == other.title and self.pages == other.pages


b1 = Book("Python 入門", 300)
b2 = Book("Python 入門", 300)

print(b1)       # 輸出：《Python 入門》（共 300 頁）
print(repr(b1)) # 輸出：Book(title='Python 入門', pages=300)
print(len(b1))  # 輸出：300
print(b1 == b2) # 輸出：True
```

### 5.2 現代 Python 技巧：`@dataclass`

如果一個類別主要是用來「儲存資料」，每次都要手寫 `__init__`、`__repr__`、`__eq__` 會很繁瑣。Python 3.7+ 內建的 `dataclasses` 模組可以自動幫你產生這些方法：

```python
from dataclasses import dataclass


@dataclass
class Product:
    name: str
    price: int
    stock: int = 0  # 預設值


item1 = Product("機械鍵盤", 2500, 10)
item2 = Product("機械鍵盤", 2500, 10)

print(item1)           # 輸出：Product(name='機械鍵盤', price=2500, stock=10)
print(item1 == item2)  # 輸出：True
```

---

## 6. 實戰綜合範例：RPG 遊戲角色系統

以下範例結合了**建構子、封裝驗證、繼承與方法覆寫、多型與 `__str__`**：

```python
class Character:
    def __init__(self, name, hp, attack_power):
        self.name = name
        self._hp = max(0, hp)
        self.attack_power = attack_power

    @property
    def hp(self):
        return self._hp

    @property
    def is_alive(self):
        return self._hp > 0

    def take_damage(self, damage):
        self._hp = max(0, self._hp - damage)
        print(f"{self.name} 受到 {damage} 點傷害，剩餘 HP：{self._hp}")

    def attack(self, target):
        print(f"{self.name} 對 {target.name} 發動普通攻擊！")
        target.take_damage(self.attack_power)

    def __str__(self):
        return f"[{self.__class__.__name__}] {self.name} (HP: {self._hp})"


class Mage(Character):
    def __init__(self, name, hp, attack_power, mp):
        super().__init__(name, hp, attack_power)
        self.mp = mp

    def attack(self, target):
        if self.mp >= 10:
            self.mp -= 10
            magic_damage = self.attack_power * 2
            print(f"{self.name} 施放火球術攻擊 {target.name}！（剩餘 MP：{self.mp}）")
            target.take_damage(magic_damage)
        else:
            print(f"{self.name} MP 不足，改用普通攻擊！")
            super().attack(target)


hero = Character("勇者", 100, 15)
mage = Mage("法師", 80, 12, 15)

print(hero)
print(mage)
mage.attack(hero)
mage.attack(hero)
```

---

## 7. 課堂練習與常見錯誤排查

### 分級練習題

1. **基礎題（屬性與方法）**
   - 建立一個 `Rectangle`（長方形）類別，包含屬性 `width` 和 `height`。
   - 實作 `area()`（回傳面積）與 `perimeter()`（回傳周長）兩個方法。
2. **進階題（封裝與驗證）**
   - 延續上一題，將 `width` 與 `height` 改用 `@property` 保護，若設定小於或等於 `0` 的數值時拋出 `ValueError`。
3. **挑戰題（繼承與多型）**
   - 建立一個 `ShoppingCart`（購物車）類別，內部用串列儲存商品，並實作 `add_item(name, price)`、`total_price()`，以及 `__len__()` 讓 `len(cart)` 可以回傳商品數量。

### 常見錯誤速查

| 錯誤現象 | 常見原因 | 解決方式 |
| :--- | :--- | :--- |
| `TypeError: method() takes 0 positional arguments but 1 was given` | 定義實例方法時忘記寫第一個參數 `self` | 補上 `def method(self):` |
| `AttributeError: 'Child' object has no attribute '...'` | 子類別覆寫 `__init__` 時忘記呼叫 `super().__init__(...)` | 在子類別 `__init__` 開頭加上 `super().__init__(...)` |
| 修改某個物件的串列，結果其他物件的串列也一起變了 | 把可變物件（`list` / `dict`）直接寫成類別屬性 | 改放到 `__init__` 內用 `self.xxx = []` 建立 |
