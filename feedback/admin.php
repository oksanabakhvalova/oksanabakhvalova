<?php
declare(strict_types=1);
require __DIR__.'/bootstrap.php';
header("Content-Security-Policy: default-src 'none'; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");
$error='';$logged=false;$rows=[];
try {
    $c=cfg();start_session();
    $logged=($_SESSION['okb_admin']??false)===true && time()-(int)($_SESSION['okb_admin_time']??0)<1800;
    if (!$logged) unset($_SESSION['okb_admin'],$_SESSION['okb_admin_time']);
    if (($_SERVER['REQUEST_METHOD']??'')==='POST') {
        csrf_check($_POST['csrf']??null);
        $action=$_POST['action']??'';
        if ($action==='login') {
            rate('admin-login',5,3600);
            if (!is_string($_POST['password']??null)||strlen($_POST['password'])>1024||!is_string($c['admin_password_hash']??null)||!password_verify($_POST['password'],$c['admin_password_hash'])) throw new FeedbackError(403,'Неверные данные для входа.');
            session_regenerate_id(true);$_SESSION['okb_admin']=true;$_SESSION['okb_admin_time']=time();$_SESSION['csrf']=bin2hex(random_bytes(32));
        } elseif ($logged) {
            $_SESSION['okb_admin_time']=time();
            if ($action==='logout') {unset($_SESSION['okb_admin'],$_SESSION['okb_admin_time']);session_regenerate_id(true);$_SESSION['csrf']=bin2hex(random_bytes(32));}
            else {
                $id=filter_var($_POST['id']??null,FILTER_VALIDATE_INT,['options'=>['min_range'=>1]]);
                if (!$id) throw new FeedbackError(422,'Некорректный комментарий.');
                if ($action==='approve') query("UPDATE okb_comments SET status='approved',moderated_at=NOW() WHERE id=? AND status='pending'",[$id]);
                elseif ($action==='reject') query("UPDATE okb_comments SET status='rejected',moderated_at=NOW() WHERE id=?",[$id]);
                elseif ($action==='delete') query('DELETE FROM okb_comments WHERE id=?',[$id]);
                elseif ($action==='reply') { $text=valid_text($_POST['reply']??null,1,2000);query("UPDATE okb_comments SET author_reply=? WHERE id=? AND status='approved'",[$text,$id]); }
                else throw new FeedbackError(400,'Неизвестное действие.');
            }
        } else throw new FeedbackError(403,'Войдите в систему.');
        header('Location: /feedback/admin.php',true,303);exit;
    }
    if ($logged) {$rows=query("SELECT id,article,display_name,email,body,status,created_at,author_reply FROM okb_comments ORDER BY (status='pending') DESC,id DESC LIMIT 200")->fetchAll();}
} catch (FeedbackError $e) {http_response_code($e->http);$error=$e->getMessage();}
catch (Throwable $e) {error_log('OKB feedback admin: '.get_class($e));http_response_code(503);$error='Модерация временно недоступна.';}
$csrf=esc($_SESSION['csrf']??'');
?><!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Модерация комментариев</title><link rel="stylesheet" href="/assets/services.css"><link rel="stylesheet" href="/assets/feedback.css"></head><body><main class="section light"><div class="wrap feedback-admin"><h1>Модерация комментариев</h1><?php if ($error!==''): ?><p role="alert"><?=esc($error)?></p><?php endif; ?>
<?php if (!$logged): ?><form method="post"><input type="hidden" name="action" value="login"><input type="hidden" name="csrf" value="<?=$csrf?>"><label>Пароль<input required type="password" name="password" autocomplete="current-password"></label><button class="button" type="submit">Войти</button></form>
<?php else: ?><form method="post"><input type="hidden" name="csrf" value="<?=$csrf?>"><button name="action" value="logout" class="button">Выйти</button></form><p>Показаны до 200 последних комментариев; сначала ожидающие проверки.</p><?php foreach ($rows as $row): ?><section class="feedback-admin-card"><h2><?=esc($row['display_name'])?> · <?=esc($row['status'])?></h2><p><?=esc($row['article'])?> · <?=esc($row['created_at'])?></p><p>Почта (закрытая): <?=esc($row['email'])?></p><p class="feedback-message"><?=esc($row['body'])?></p><form method="post"><input type="hidden" name="csrf" value="<?=$csrf?>"><input type="hidden" name="id" value="<?=esc($row['id'])?>"><div class="actions"><?php if ($row['status']==='pending'): ?><button class="button" name="action" value="approve">Опубликовать</button><?php endif; ?><button class="button" name="action" value="reject">Скрыть</button><button class="button" name="action" value="delete">Удалить</button></div><?php if ($row['status']==='approved'): ?><label>Ответ автора<textarea name="reply" maxlength="2000" rows="3"><?=esc($row['author_reply']??'')?></textarea></label><button class="button" name="action" value="reply">Сохранить ответ</button><?php endif; ?></form></section><?php endforeach; ?><?php endif; ?></div></main></body></html>
