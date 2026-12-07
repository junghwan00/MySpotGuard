from django.db import models
from django.utils import timezone

class Post(models.Model):
    author = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    text = models.TextField()
    created_date = models.DateTimeField(default=timezone.now)
    published_date = models.DateTimeField(blank=True, null=True)
    image = models.ImageField(upload_to='images/%Y/%m/%d/', default='images/default_error.png')

    def publish(self):
        self.published_date = timezone.now()
        self.save()

    def __str__(self):
        return self.title

class IntakeEvent(models.Model):
    """FinalTerm 자유기능 F2(Service): 음료 섭취 1건 기록.
    Edge(changedetection.py)가 컵/병이 '등장 -> 사라짐'하는 것을 보고 섭취 1건으로 판정해 전송한다.
    """
    author = models.ForeignKey('auth.User', on_delete=models.CASCADE)
    drink_type = models.CharField(max_length=50)  # 예: 'cup', 'bottle', 'wine glass'
    started_at = models.DateTimeField()   # 음료가 처음 등장한 시각
    ended_at = models.DateTimeField()     # 음료가 사라진(치워진) 시각
    duration_seconds = models.FloatField()
    created_date = models.DateTimeField(default=timezone.now)
    image = models.ImageField(upload_to='intake/%Y/%m/%d/', blank=True, null=True)

    def __str__(self):
        return '{0} ({1}초) @ {2}'.format(self.drink_type, round(self.duration_seconds, 1), self.ended_at)
