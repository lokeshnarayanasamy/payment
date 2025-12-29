from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from decimal import Decimal
from django.conf import settings
from django.db.models import Sum


# ------------------ USER & MANAGER ------------------

class UserManager(BaseUserManager):
    def create_user(self, phone):
        if not phone:
            raise ValueError("Phone number is required")
        user = self.model(phone=phone)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None):
        user = self.create_user(phone)
        user.is_admin = True
        user.set_password(password)  # optional
        user.save(using=self._db)
        return user

class User(AbstractBaseUser):
    phone = models.CharField(max_length=15, unique=True)
    otp = models.CharField(max_length=6, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    is_admin = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = 'phone'
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.phone

    @property
    def is_staff(self):
        return self.is_admin

    def has_perm(self, perm, obj=None):
        return self.is_admin

    def has_module_perms(self, app_label):
        return self.is_admin


# ------------------ BUSINESS REGISTRATION ------------------

class BusinessRegistration(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, null=True, blank=True)
    full_name = models.CharField(max_length=100)
    BUSINESS_TYPE_CHOICES = [
        ('Individual', 'Individual'),
        ('Organization', 'Organization'),
    ]
    business_type = models.CharField(max_length=20, choices=BUSINESS_TYPE_CHOICES, default='Individual')
    business_email = models.CharField(max_length=255, unique=True, null=True)
    business_name = models.CharField(max_length=255, unique=True)
    logo = models.ImageField(upload_to='Company_logo/', null=True, blank=True)
    registration_date = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.full_name} - {self.business_name}"



# ------------------ CATEGORY ------------------

class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True)
    slug = models.SlugField(max_length=140, unique=True)
    parent = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='children')
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = "Categories"
        ordering = ['name']

    def __str__(self):
        return f"{self.parent.name} > {self.name}" if self.parent else self.name

# ------------------ PRODUCT ------------------

class Product(models.Model):
    sku = models.CharField(max_length=50, unique=True, blank=True, null=True)
    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, blank=True, related_name='products')
    owner = models.ForeignKey(BusinessRegistration, on_delete=models.SET_NULL, null=True, blank=True, related_name='products')
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2, default=0.00)
    discount_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    stock = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    image = models.ImageField(upload_to='product_images/', null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['sku']), models.Index(fields=['slug'])]

    def __str__(self):
        return self.name

    def get_price(self):
        return self.discount_price if self.discount_price else self.price

    def get_discount_percentage(self):
        if self.discount_price and self.discount_price < self.price and self.price > 0:
            discount_amount = self.price - self.discount_price
            return round((discount_amount / self.price) * 100)
        return 0





class Group(models.Model):
    name = models.CharField(max_length=150, unique=True)
    owner = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='groups')
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        verbose_name = "Group"
        verbose_name_plural = "Groups"

    def __str__(self):
        return self.name

    # optional helper: member count
    def member_count(self):
        return getattr(self, 'members', []).count()  # if related_name='members' on Member


class Member(models.Model):    
    owner = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)  
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15, blank=True, null=True)
    email = models.EmailField(blank=True, null=True)
    role = models.CharField(max_length=100, default="Member")
    is_active = models.BooleanField(default=True)
    join_date = models.DateTimeField(auto_now_add=True)

    # Newly added fields
    alt_phone = models.CharField(max_length=15, null=True, blank=True)
    notes = models.TextField(null=True, blank=True)
    profile_image = models.ImageField(upload_to='member_profiles/', null=True, blank=True)
    kyc_document = models.FileField(upload_to='kyc_docs/', null=True, blank=True)

    # Relation
    products = models.ManyToManyField(Product, blank=True)
    group = models.ForeignKey(Group, on_delete=models.CASCADE, null=True, blank=True)


    def __str__(self):
        # Avoid attribute error if group missing in your previous example
        group_name = getattr(self, 'group', None)
        gname = group_name.name if group_name and hasattr(group_name, 'name') else '—'
        return f"{self.full_name} ({gname})"

    # Helper: get all payments for this member
    def get_payments(self):
        return self.payments.all()

    # Helper: total paid by member across payments
    def total_paid(self):
        total = self.payments.aggregate(total=Sum('paid_amount'))['total']
        return total if total is not None else Decimal('0.00')

    # Helper: total due across payments
    def total_due(self):
        total = self.payments.aggregate(total=Sum('due_amount'))['total']
        return total if total is not None else Decimal('0.00')


class Payment(models.Model):
    PAYMENT_METHODS = [
        ('cash', 'Cash'),
        ('card', 'Card'),
        ('upi', 'UPI'),
        ('bank', 'Bank Transfer'),
        ('other', 'Other'),
    ]

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    paid_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    due_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'), editable=False)
    method = models.CharField(max_length=20, choices=PAYMENT_METHODS, blank=True, null=True)
    due_date = models.DateField(null=True, blank=True)
    paid_date = models.DateTimeField(null=True, blank=True)  # when payment was settled/partially paid
    note = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)

    def save(self, *args, **kwargs):
        # Ensure due_amount is consistent
        try:
            amt = Decimal(self.amount or 0)
            paid = Decimal(self.paid_amount or 0)
        except Exception:
            amt = Decimal('0.00')
            paid = Decimal('0.00')
        self.due_amount = max(Decimal('0.00'), (amt - paid))
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Payment #{self.pk} — {self.member.full_name} — total {self.amount} paid {self.paid_amount}"



